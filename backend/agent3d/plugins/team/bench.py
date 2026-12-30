"""El banco de pruebas de cada ayudante: otro Agent3D, en su propio proceso, con una copia del proyecto.

Así una ayudante enciende y prueba sin parar a nadie: ni ocupa la física que ve la persona, ni le afecta lo que cambien las
demás mientras tanto. Usa las mismas herramientas de siempre; aquí solo se desvían. Lo que pasa en el banco no toca el proyecto.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import weakref
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from ...core import memory
from ...core.errors import A3DError
from ...core.runtime import REPO

if TYPE_CHECKING:
    from ...core.runtime import Runtime
    from .state import Member

log = logging.getLogger("agent3d.team")
STARTS = {"electronics.start", "motion.live_start"}
RUNS = STARTS | {"electronics.read", "firmware.send", "motion.live_read", "motion.live_control", "motion.live_pull", "motion.live_drive", "motion.live_release"}
JOBS = {"jobs.wait", "jobs.get", "jobs.cancel"}
MOST = 3  # Cada banco ocupa unos cientos de MB
IDLE = 600.0  # s sin usarse
BOOT = 60.0
WAIT = 90.0  # s que un banco sin nadie espera abierto
ROOMY = 3.0  # GB libres para poder dejarlo esperando
_lock = threading.Lock()


class Bench:
    def __init__(self, rt: Runtime, name: str) -> None:
        self.rt, self.name = rt, name
        self.lock = threading.RLock()
        self.file = rt.home / "cache" / "bancos" / f"{name}-{uuid.uuid4().hex[:8]}.a3d"
        self.proc: subprocess.Popen[bytes] | None = None
        self.port = 0
        self.jobs: set[str] = set()
        self.on = False  # Con una copia cargada
        self.used = time.monotonic()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def _boot(self) -> None:
        if self.proc and self.proc.poll() is None:
            return
        with memory.room(0.6, hint="Cierra otros programas y repite: la copia de pruebas es otro Agent3D."):
            pass
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        env = {**os.environ, "AGENT3D_HOME": str(self.rt.home), "AGENT3D_SYNC": "0", "AGENT3D_BENCH": "1", "OPENBLAS_NUM_THREADS": "2"}
        self.proc = subprocess.Popen(  # noqa: S603 - lista de argumentos, sin shell
            [sys.executable, "-m", "agent3d.cli", "serve", "--port", str(self.port), "--bench"], cwd=REPO / "backend", env=env,
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        end = time.monotonic() + BOOT
        while time.monotonic() < end and self.proc.poll() is None:
            with contextlib.suppress(OSError), urllib.request.urlopen(f"{self.url}/api/x/team", timeout=2):  # noqa: S310
                return
            time.sleep(0.15)
        self.close()
        raise A3DError("bench_failed", "No se pudo abrir tu banco de pruebas.", hint="Vuelve a intentarlo o pide a la directora que lo pruebe ella.")

    def _post(self, path: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
        request = urllib.request.Request(self.url + path, json.dumps(body).encode(), {"content-type": "application/json"})  # noqa: S310
        try:
            with urllib.request.urlopen(request, timeout=timeout) as r:  # noqa: S310
                return json.load(r)
        except urllib.error.HTTPError as exc:
            with contextlib.suppress(ValueError):
                if "ok" in (out := json.loads(exc.read())):
                    return out
            raise A3DError("bench_failed", "Tu banco de pruebas no contestó bien.", hint="Vuelve a encender.") from exc
        except OSError as exc:
            self.on = False
            raise A3DError("bench_failed", "Se perdió tu banco de pruebas.", hint="Vuelve a encender.") from exc

    def fetch(self, path: str) -> bytes:
        with urllib.request.urlopen(self.url + path, timeout=60) as r:  # noqa: S310
            return bytes(r.read())

    def load(self) -> None:
        """Copia el proyecto tal como está ahora y lo abre en el banco."""
        with self.rt.bus.lock:
            project = self.rt.project
            photo = project.photo()
        photo.document = photo.document.model_copy(update={"name": f"Banco de {self.name} · {photo.document.name}"})  # Que nadie lo tome por el de verdad
        self.file.parent.mkdir(parents=True, exist_ok=True)
        photo.save(self.file)
        project._step = photo._step
        self._boot()
        out = self._post("/api/commands/project.open", {"params": {"path": str(self.file), "discard": True}, "actor": "human", "client": "banco", "confirmed": True}, 60)
        if not out.get("ok"):
            raise A3DError("bench_failed", "Tu banco no pudo abrir la copia del proyecto.", details=out.get("error"))
        self.on = True

    def call(self, name: str, args: dict[str, Any], wait: float) -> dict[str, Any]:
        with self.lock:
            self.used = time.monotonic()
            if name in STARTS:
                self.load()
            elif not self.on:
                raise A3DError("bench_off", "Tu banco de pruebas está apagado.", status=409, hint="Enciéndelo con electronics.start o motion.live_start.")
            out = self._post("/api/x/agent/call", {"name": name, "arguments": args, "wait": min(wait, 120)}, wait + 60)
            if job := (out.get("job") or {}).get("id"):
                self.jobs.add(job)
            self.used = time.monotonic()
        if name in STARTS and out.get("ok") and isinstance(out.get("result"), dict):
            out["result"]["bench"] = {"url": self.url, "note": "Es tu banco: una copia del proyecto de ahora mismo. No para a nadie ni cambia el proyecto. Si cambias el diseño, vuelve a encender."}
        return out

    def ask(self, name: str, params: dict[str, Any], check: Callable[[], None]) -> Any:
        """Un comando en la copia, esperando a su trabajo si lo lanza. `check` corta la espera si se cancela."""
        out = self._post(f"/api/commands/{name}", {"params": params, "actor": "human", "client": "banco", "confirmed": True}, 900)
        while out.get("ok") and (job := out.get("job")) and job["status"] in ("queued", "running"):
            check()
            out = self._post("/api/commands/jobs.wait", {"params": {"job": job["id"], "timeout": 1}, "actor": "human", "client": "banco"}, 60)
            if out.get("ok"):
                out["job"] = out["result"]
        if (error := out.get("error") or (out.get("job") or {}).get("error")) or not out.get("ok"):
            error = error or {}
            raise A3DError(error.get("code", "bench_failed"), error.get("message", "La copia de pruebas no contestó bien."), hint=error.get("hint"))
        return out["job"]["result"] if out.get("job") else out.get("result")

    def close(self) -> None:
        self.on = False
        proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            with contextlib.suppress(OSError):
                proc.stdin.close()  # type: ignore[union-attr]
            try:
                proc.wait(3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(5)
        with contextlib.suppress(OSError):
            self.file.unlink()


class Ready:
    """Un banco ya abierto que espera un rato al siguiente trabajo: abrir otro Agent3D cuesta más que casi todo lo que luego se le pide."""

    def __init__(self, rt: Runtime) -> None:
        self.rt, self.lock = rt, threading.Lock()
        self.bench: Bench | None = None
        self.timer: threading.Timer | None = None
        rt.closers.append(self.drop)
        me = weakref.ref(self)
        memory.cleaners.append(lambda: (x := me()) is not None and x.drop())

    def _swap(self, bench: Bench | None) -> Bench | None:
        with self.lock:
            old, self.bench = self.bench, bench
            if self.timer is not None:
                self.timer.cancel()
            self.timer = None
            if bench is not None:
                self.timer = threading.Timer(WAIT, self.drop)
                self.timer.daemon = True
                self.timer.start()
        return old

    def take(self, name: str) -> Bench:
        if (b := self._swap(None)) is not None:
            if b.proc is not None and b.proc.poll() is None:
                b.name = name
                return b
            b.close()
        return Bench(self.rt, name)

    def give(self, bench: Bench) -> None:
        """Lo deja listo para otro. Con poca memoria se cierra: ocupa medio giga."""
        left = memory.free()
        old = self._swap(bench) if left is None or left > ROOMY else bench
        if old is not None:
            old.close()

    def drop(self) -> None:
        if (b := self._swap(None)) is not None:
            b.close()


def ready(rt: Runtime) -> Ready:
    with _lock:
        if (out := rt.__dict__.get("_ready_bench")) is None:
            out = rt.__dict__["_ready_bench"] = Ready(rt)
        return out


class Benches:
    def __init__(self, rt: Runtime, tell: Callable[[], None]) -> None:
        self.rt = rt
        self.tell = tell  # La persona ve en la isla del equipo qué bancos hay, y puede asomarse
        self.all: dict[str, Bench] = {}
        self.lock = threading.Lock()
        self.timer: threading.Timer | None = None

    def takes(self, name: str, args: dict[str, Any], member: Member | None) -> bool:
        """¿Va al banco de esa ayudante? La directora prueba en la física que ve la persona."""
        if member is None or member.director:
            return False
        if name in JOBS:
            return (b := self.all.get(member.name)) is not None and args.get("job") in b.jobs
        return name in RUNS

    def call(self, member: Member, name: str, args: dict[str, Any], wait: float) -> dict[str, Any]:
        with self.lock:
            bench = self.all.get(member.name)
            if bench is None:
                if name not in STARTS:
                    raise A3DError("bench_off", "Tu banco de pruebas está apagado.", status=409, hint="Enciéndelo con electronics.start o motion.live_start.")
                if len(self.all) >= MOST:
                    raise A3DError("benches_full", f"Ya hay {MOST} bancos de pruebas encendidos.", status=409, hint="Espera a que una ayudante salga, o pide a la directora que lo pruebe ella.")
                bench = self.all[member.name] = Bench(self.rt, member.name)
            if self.timer is None:
                self._watch()
        out = bench.call(name, args, wait)
        if name in STARTS:
            self.tell()
        return out

    def _watch(self) -> None:
        self.timer = threading.Timer(60, self._tidy)
        self.timer.daemon = True
        self.timer.start()

    def _tidy(self) -> None:
        with self.lock:
            old = [k for k, b in self.all.items() if time.monotonic() - b.used > IDLE]
            gone = [self.all.pop(k) for k in old]
            self.timer = None
            if self.all:
                self._watch()
        for b in gone:
            b.close()
        if gone:
            self.tell()

    def url(self, name: str) -> str | None:
        b = self.all.get(name)
        return b.url if b and b.on else None

    def drop(self, name: str | None = None, wait: bool = False) -> None:
        with self.lock:
            gone = [b for k in ([name] if name else list(self.all)) if (b := self.all.pop(k, None))]
        for b in gone:
            if wait:
                b.close()
            else:
                threading.Thread(target=b.close, daemon=True).start()
