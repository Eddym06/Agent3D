"""Copia de lo que no se ha guardado, por si Agent3D se cierra a medias.

Cada Agent3D abierto tiene su carpeta en `cache/recuperar/`, cerrada con llave mientras vive. Al arrancar, las carpetas sin
dueño son trabajo perdido: se ofrece y nadie lo borra salvo quien lo descarte. Nunca escribe en los archivos de la persona.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO

from .errors import A3DError, NotFound
from .project import Project, new_id

if TYPE_CHECKING:
    from .runtime import Runtime

log = logging.getLogger("agent3d.rescue")
QUIET = 5.0  # s sin cambios antes de copiar
AT_MOST = 60.0  # s trabajando sin parar: se copia igual
SHARE = 20  # Copiar no ocupa más de 1/20 del tiempo
KEEP_DAYS = 30


def _lock(file: BinaryIO) -> bool:
    """La llave la suelta el sistema aunque el programa muera de golpe."""
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _free(folder: Path) -> bool:
    try:
        with (folder / "llave").open("r+b") as f:
            return _lock(f)
    except FileNotFoundError:
        return True
    except OSError:
        return False


class Rescue:
    def __init__(self, app: Runtime) -> None:
        self.app = app
        self.root = app.home / "cache" / "recuperar"
        self.mine: Path | None = None
        self._key: BinaryIO | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._writing = threading.Lock()
        self._copied: tuple[Any, ...] | None = None

    # --- Copiar ------------------------------------------------------------------------------

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._watch, name="agent3d-recuperar", daemon=True)
            self._thread.start()

    def close(self) -> None:
        if self._thread is None:
            return
        self._stop.set()
        self._thread.join(30)
        self._thread = None
        self._safely(self.copy)  # Lo último, por si se cierra con cambios
        if self._key:
            self._key.close()
        if self.mine and not (self.mine / "proyecto.a3d").is_file():
            shutil.rmtree(self.mine, ignore_errors=True)

    def _now(self) -> tuple[Any, ...]:
        p = self.app.project
        return p, p.revision, p.dirty, tuple((k, id(v)) for k, v in p.results.items()), tuple(p.versions)

    def _watch(self) -> None:
        seen, since, last, cost = self._now(), time.monotonic(), time.monotonic(), 0.0
        while not self._stop.wait(1.0):
            now, clock = self._now(), time.monotonic()
            if now != seen:
                seen, since = now, clock
            due = not now[2] or clock - since >= QUIET or clock - last >= AT_MOST
            if now != self._copied and due and (not now[2] or clock - last >= cost * SHARE):  # Borrar la copia de lo ya guardado no espera
                self._safely(self.copy)
                last = time.monotonic()
                cost = last - clock

    def _safely(self, fn: Any) -> None:
        try:
            fn()
        except Exception:
            log.warning("No se pudo guardar la copia de recuperación", exc_info=True)

    def _own(self) -> Path:
        if self.mine is None:
            folder = self.root / new_id("r")
            folder.mkdir(parents=True)
            self._key = (folder / "llave").open("w+b")
            self._key.write(b"0")
            self._key.flush()
            self._key.seek(0)
            _lock(self._key)
            self.mine = folder
        return self.mine

    def copy(self) -> None:
        """Copia el proyecto si tiene algo sin guardar; si no, quita la copia que hubiera. El candado solo se toma para la foto."""
        with self._writing:
            with self.app.bus.lock:
                now, project = self._now(), self.app.project
                photo = project.photo() if project.dirty and (project.document.parts or project.document.ext) else None
            if photo is None:
                self._forget()
            else:
                folder = self._own()
                photo.save(folder / "proyecto.a3d")
                project._step = photo._step  # Escribir la geometría es lo lento: que valga para el próximo guardado
                about = {"name": photo.document.name, "parts": len(photo.document.parts), "saved": time.time(), "original": str(project.path) if project.path else None}
                (folder / "ficha.json").write_text(json.dumps(about, ensure_ascii=False), "utf-8")
                if self.app.project is not project:
                    self._forget()  # Se abrió otro mientras se escribía
            self._copied = now

    def _forget(self) -> None:
        if self.mine:
            for name in ("ficha.json", "proyecto.a3d"):
                (self.mine / name).unlink(missing_ok=True)

    # --- Recuperar ---------------------------------------------------------------------------

    def _lost(self) -> dict[str, Path]:
        """Las copias de un Agent3D que ya no está abierto."""
        if not self.root.is_dir():
            return {}
        found = {}
        for folder in self.root.iterdir():
            if folder == self.mine or not folder.is_dir() or not _free(folder):
                continue
            file = folder / "proyecto.a3d"
            with contextlib.suppress(OSError):
                if file.is_file() and time.time() - file.stat().st_mtime < KEEP_DAYS * 86400:
                    found[folder.name] = folder
                elif time.time() - folder.stat().st_mtime > 60:
                    shutil.rmtree(folder, ignore_errors=True)
        return found

    def list(self) -> list[dict[str, Any]]:
        out = []
        for key, folder in self._lost().items():
            try:
                about = json.loads((folder / "ficha.json").read_text("utf-8"))
                out.append({"id": key, "name": str(about["name"]), "parts": int(about["parts"]), "saved": float(about["saved"]), "original": about.get("original")})
            except (OSError, ValueError, KeyError, TypeError):
                out.append({"id": key, "name": "Sin título", "parts": None, "saved": (folder / "proyecto.a3d").stat().st_mtime, "original": None})
        return sorted(out, key=lambda c: -c["saved"])

    def _find(self, key: str) -> Path:
        lost = self._lost()
        if key not in lost:
            raise NotFound("recovery", key, list(lost))
        return lost[key]

    def drop(self, key: str) -> None:
        shutil.rmtree(self._find(key))

    def load(self, key: str) -> Project:
        """El proyecto recuperado, sin archivo propio: guardarlo pide un nombre y no pisa el original."""
        try:
            project = Project.load(self._find(key) / "proyecto.a3d")
        except A3DError as exc:
            if exc.code == "a3d_corrupt":
                raise A3DError("a3d_corrupt", "La copia se quedó a medias y no se puede leer.", hint="Descártala con drop=true y abre el último archivo guardado.") from exc
            raise
        project.path = None
        project.touch()
        return project
