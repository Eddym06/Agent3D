"""Trabajos en segundo plano: progreso, cancelación y caché en disco."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import memory
from .errors import A3DError, Cancelled, NotFound
from .events import EventHub
from .models import Actor, JobInfo
from .sharing import WHO

log = logging.getLogger("agent3d.jobs")


class JobContext:
    """Lo que un trabajo usa para informar y para saber si debe parar."""

    def __init__(self, manager: JobManager, info: JobInfo) -> None:
        self._manager = manager
        self.info = info
        self._cancel = threading.Event()
        self._last = 0.0

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def check(self) -> None:
        """Llámalo a menudo dentro de bucles largos."""
        if self._cancel.is_set():
            raise Cancelled()

    def progress(self, fraction: float | None, message: str | None = None) -> None:
        self.check()
        if fraction is not None:
            self.info.progress = min(max(float(fraction), 0.0), 1.0)
        changed = message is not None and message != self.info.message
        if message is not None:
            self.info.message = message
        now = time.monotonic()
        if changed or now - self._last > 0.1:
            self._last = now
            self._manager.announce(self.info)

    def run_process(self, args: list[str], *, cwd: Path, env: dict[str, str] | None = None,
                    on_line: Callable[[str], None] | None = None, timeout: float = 3600,
                    enough: Callable[[], bool] | None = None, gentle: bool = False) -> tuple[int, str]:
        """Ejecuta un programa externo que muere si el trabajo se cancela. Devuelve (código, salida). `enough` dice cuándo vale lo
        que ya hay, y entonces se para; `gentle` cede el procesador a lo demás."""
        self.check()
        flags = subprocess.CREATE_NO_WINDOW | (subprocess.BELOW_NORMAL_PRIORITY_CLASS if gentle else 0) if os.name == "nt" else 0
        proc = subprocess.Popen(  # noqa: S603 - lista de argumentos, sin shell
            args, cwd=cwd, env={**os.environ, **(env or {})}, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", creationflags=flags,
        )
        family = memory.Family(int(getattr(proc, "_handle", 0) or 0))
        lines: list[str] = []

        def pump() -> None:
            assert proc.stdout
            for line in proc.stdout:
                lines.append(line)
                if on_line:
                    try:
                        on_line(line.rstrip())
                    except Cancelled:
                        return
                    except Exception:
                        log.exception("on_line")

        reader = threading.Thread(target=pump, daemon=True)
        reader.start()
        deadline = time.monotonic() + timeout
        try:
            while proc.poll() is None:
                if self._cancel.wait(0.05):
                    raise Cancelled()
                if time.monotonic() > deadline:
                    raise A3DError("process_timeout", f"{Path(args[0]).name} superó el tiempo máximo.")
                if enough and enough():
                    break
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            memory.outside(family.close())
            reader.join(timeout=5)
        return proc.returncode, "".join(lines)


class JobManager:
    def __init__(self, hub: EventHub, cache_dir: Path, workers: int = 3) -> None:
        self.hub = hub
        self.cache_dir = cache_dir
        self._pool = ThreadPoolExecutor(workers, thread_name_prefix="a3d-job")
        # Las descargas, de una en una: comparten archivos, y así no quitan sitio a los cálculos ni a quien las espera
        self._downloads = ThreadPoolExecutor(1, thread_name_prefix="a3d-descarga")
        self._jobs: dict[str, tuple[JobContext, Future[Any]]] = {}
        self._fetching: set[str] = set()
        self._lock = threading.Lock()

    def announce(self, info: JobInfo) -> None:
        self.hub.publish("job.updated", {"job": info.model_dump()}, info.actor, info.by)

    def start(self, command: str, title: str, fn: Callable[[JobContext], Any], *,
              actor: Actor = "human", by: str | None = None, draft: bool = False, download: bool = False, size: float = 1.0) -> JobInfo:
        """`size` es el tamaño del caso, en lo que sea: sirve para recordar cuánta memoria pidió otro parecido."""
        info = JobInfo(id="job_" + uuid.uuid4().hex[:10], command=command, title=title, status="queued",
                       actor=actor, by=by, draft=draft, created=time.time())
        ctx = JobContext(self, info)

        def run() -> None:
            WHO.set(by)  # Los hilos se reutilizan: cada trabajo dice siempre de quién es.
            try:
                ctx.check()
                info.status = "running"
                self.announce(info)
                with memory.job_room(command, size, ctx):
                    info.result = fn(ctx)
                info.progress = 1.0
                info.status = "done"
            except Cancelled:
                info.status = "cancelled"
            except A3DError as exc:
                info.status, info.error = "failed", exc.to_dict()
            except MemoryError:
                log.exception("Sin memoria en %s", command)
                info.status = "failed"
                info.error = {"code": "out_of_memory", "message": "Al equipo le faltó memoria para este cálculo.",
                              "hint": "Prueba con menos detalle, o cierra otros programas y repite.", "details": None}
            except Exception as exc:
                log.exception("Falló %s", command)
                info.status = "failed"
                info.error = {"code": "internal", "message": "El cálculo falló de forma inesperada.",
                              "hint": "Revisa el registro del servidor.", "details": f"{type(exc).__name__}: {exc}"}
            finally:
                info.finished = time.time()
                self.announce(info)

        self.announce(info)
        with self._lock:
            done = [k for k, (c, _) in self._jobs.items() if c.info.finished]
            for k in done[:-40]:
                del self._jobs[k]
                self._fetching.discard(k)
            if download:
                self._fetching.add(info.id)
            self._jobs[info.id] = (ctx, (self._downloads if download else self._pool).submit(run))
        return info

    def get(self, job_id: str) -> JobInfo:
        if job_id not in self._jobs:
            raise NotFound("job", job_id, list(self._jobs))
        return self._jobs[job_id][0].info

    def list(self) -> list[JobInfo]:
        with self._lock:
            return [c.info for c, _ in self._jobs.values()]

    def cancel(self, job_id: str) -> JobInfo:
        info = self.get(job_id)
        ctx, future = self._jobs[job_id]
        ctx._cancel.set()
        if future.cancel():
            info.status, info.finished = "cancelled", time.time()
            self.announce(info)
        return info

    def cancel_calculations(self) -> None:
        """Al cambiar de proyecto sobran sus cálculos. Las descargas siguen: son para Agent3D, no para ese proyecto."""
        with self._lock:
            going = [c.info.id for c, _ in self._jobs.values() if not c.info.finished and c.info.id not in self._fetching]
        for job_id in going:
            self.cancel(job_id)

    def wait(self, job_id: str, timeout: float | None = None) -> JobInfo:
        info = self.get(job_id)
        try:
            self._jobs[job_id][1].result(timeout)
        except Exception:
            pass  # El estado del trabajo ya lo cuenta.
        return info

    def shutdown(self) -> None:
        for ctx, _ in list(self._jobs.values()):
            ctx._cancel.set()
        for pool in (self._pool, self._downloads):
            pool.shutdown(wait=False, cancel_futures=True)

    # Caché: carpeta por huella de los datos de entrada.
    def cache_key(self, *parts: Any) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:24]

    def cache_path(self, plugin: str, key: str) -> Path:
        path = self.cache_dir / plugin / key
        path.mkdir(parents=True, exist_ok=True)
        return path
