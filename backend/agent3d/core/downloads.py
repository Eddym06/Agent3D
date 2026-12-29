"""Descargas con permiso: una lista de paquetes con lo que llevan, la velocidad y su comprobación. La isla de la web las pinta."""

from __future__ import annotations

import hashlib
import os
import tarfile
import time
import zipfile
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import suppress
from pathlib import Path, PurePosixPath
from types import TracebackType
from typing import Any

import httpx

from .errors import A3DError, Cancelled
from .jobs import JobContext
from .models import Download, DownloadItem

TRIES = 4
_active: set[str] = set()
_WINDOW = 3.0  # Segundos que se promedian: menos, y la cifra baila


class Downloads:
    """`with Downloads(job, [("Compilador", 120_000_000)]) as d: d.fetch("Compilador", url, size, sha256, archivo)`.
    `params`: con qué volver a pedir el mismo trabajo si falla."""

    def __init__(self, job: JobContext, items: list[tuple[str, int | None]], params: dict[str, Any] | None = None) -> None:
        self._key = job.info.command + repr(sorted(name for name, _ in items))
        self.job, self._marks = job, deque[tuple[float, int]]()
        self._items = {name: DownloadItem(name=name, size=size) for name, size in items}
        self.state = job.info.download = Download(items=list(self._items.values()), params=params or {})
        self._before: dict[str, int] = {}  # Lo ya bajado de un paquete hecho de varios archivos

    def __enter__(self) -> Downloads:
        if self._key in _active:
            raise A3DError("already_installing", "Esa descarga ya está en marcha.", status=409)
        _active.add(self._key)
        return self

    def __exit__(self, kind: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None) -> None:
        _active.discard(self._key)
        self.state.speed = None
        if exc is None:
            return
        for item in self._items.values():
            if item.state in ("downloading", "installing"):
                item.state = "failed"
        if isinstance(exc, OSError):
            raise A3DError("disk_error", "No se pudo guardar la descarga.", hint="Comprueba el espacio libre y los permisos de la carpeta.", details=str(exc)) from exc

    def announce(self, message: str | None = None) -> None:
        sizes = [(i.size, i.size if i.state in ("done", "installing") else min(i.done, i.size)) for i in self._items.values() if i.size]
        total = sum(s for s, _ in sizes)
        self.job.progress(sum(d for _, d in sizes) / total if total else None, message)

    def _set(self, name: str, state: str, message: str) -> None:
        item = self._items[name]
        item.state, self.state.speed = state, None  # type: ignore[assignment]
        self._marks.clear()
        self.announce(message)

    def installing(self, name: str) -> None:
        self._set(name, "installing", f"Instalando {name}")

    def done(self, name: str) -> None:
        self._set(name, "done", f"{name}: listo")

    def count(self, name: str, done: int) -> None:
        """Lleva `done` bytes de este paquete. Lo usa `fetch`, y quien mida la descarga de otro programa."""
        item, now = self._items[name], time.monotonic()
        if item.state != "downloading":
            self._set(name, "downloading", f"Descargando {name}")
        item.done = done
        self._marks.append((now, done))
        while now - self._marks[0][0] > _WINDOW:
            self._marks.popleft()
        first, before = self._marks[0]
        if now - first > 0.4:
            self.state.speed = max(0.0, (done - before) / (now - first))
        self.announce()

    def fetch(self, name: str, url: str, size: int, sha256: str, out: Path, head: bool = False) -> Path:
        """Descarga un archivo a `out` y lo comprueba. Si se corta, sigue por donde iba. Varios archivos pueden ser un solo paquete.
        `head`: solo sus primeros `size` bytes, cuando el resto no hace falta."""
        base = self._before.get(name, 0)
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_name(out.name + ".part")
        self.count(name, base)
        if out.is_file() and out.stat().st_size == size and _sha256(out) == sha256:  # De un intento anterior
            self._before[name] = base + size
            return out
        try:
            for attempt in range(TRIES):
                try:
                    self._stream(url, size, part, lambda got: self.count(name, base + got), head)
                    break
                except httpx.HTTPError as exc:
                    refused = isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500
                    if refused or attempt == TRIES - 1:
                        raise A3DError("download_failed", f"No se pudo descargar: {name}.", hint="Comprueba la conexión y prueba otra vez.", details=str(exc)) from exc
                    self.state.speed = None
                    self.announce()
                    self.job._cancel.wait(1 + attempt)
            if part.stat().st_size != size or _sha256(part) != sha256:
                part.unlink()
                raise A3DError("checksum", "La descarga no coincide con la versión verificada y se ha descartado.", hint="Prueba otra vez.", details={"file": out.name})
        except Cancelled:
            part.unlink(missing_ok=True)
            raise
        part.replace(out)
        self._before[name] = base + size
        return out

    def _stream(self, url: str, size: int, part: Path, count: Callable[[int], None], head: bool = False) -> None:
        got = part.stat().st_size if part.is_file() else 0
        if got == size:
            return
        if got > size:
            got = 0
        wanted = {"Range": f"bytes={got}-{size - 1 if head else ''}"} if got or head else {}
        with httpx.stream("GET", url, follow_redirects=True, timeout=30, headers=wanted) as r:
            r.raise_for_status()
            if got and r.status_code != 206:  # No sabe seguir: desde el principio
                got = 0
            with part.open("ab" if got else "wb") as f:
                for chunk in r.iter_bytes(1 << 17):
                    if head:  # Si el servidor lo manda entero, se deja de escuchar
                        chunk = chunk[: size - got]
                    f.write(chunk)
                    got += len(chunk)
                    if got > size:
                        break
                    count(got)
                    if head and got == size:
                        break
        if got < size:
            raise httpx.ReadError(f"{got} de {size} bytes")


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def long(path: Path) -> Path:
    """En Windows, para que quepan rutas de más de 260 letras."""
    text = str(path.resolve())
    return Path("\\\\?\\" + text) if os.name == "nt" and not text.startswith("\\\\") else Path(text)


def files_of(archive: Path) -> Iterator[tuple[str, Callable[[], Any], bool]]:
    """(ruta, cómo abrirlo, si es ejecutable) de cada archivo de un .zip o de un .tar comprimido, en su orden."""
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                if not info.is_dir():
                    yield info.filename, lambda info=info: z.open(info), bool(info.external_attr >> 16 & 0o111)
        return
    with tarfile.open(archive, "r|*") as tar:
        for member in tar:
            if member.isreg():
                yield member.name, lambda member=member: tar.extractfile(member), bool(member.mode & 0o111)


def extract(archive: Path, dest: Path, job: JobContext, keep: Callable[[str], bool] = lambda _: True, strip: int = 1) -> int:
    """Escribe en `dest` solo los archivos que `keep` acepta, sin las primeras `strip` carpetas. Devuelve cuántos bytes ocupan."""
    root, total = long(dest), 0
    for name, read, runs in files_of(archive):
        job.check()
        path = PurePosixPath(name.removeprefix("./"))
        if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
            raise A3DError("unsafe_archive", "El paquete contiene una ruta no permitida.", details={"member": name})
        inside = "/".join(path.parts[strip:])
        if not inside or not keep(inside):
            continue
        out = root.joinpath(*path.parts[strip:])
        out.parent.mkdir(parents=True, exist_ok=True)
        with read() as src, out.open("wb") as f:
            while chunk := src.read(1 << 20):
                total += f.write(chunk)
        if runs and os.name != "nt":
            out.chmod(0o755)
    return total


def settle(work: Path, target: Path) -> None:
    """Pone en su sitio una carpeta ya completa. En Windows el antivirus puede retener un momento lo recién escrito."""
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(6):
        with suppress(PermissionError):
            long(work).replace(long(target))
            return
        time.sleep(0.5 * (attempt + 1))
    long(work).replace(long(target))
