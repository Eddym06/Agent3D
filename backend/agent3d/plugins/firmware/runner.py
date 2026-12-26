"""El proceso aparte donde corre el programa del usuario, y cómo se le habla.

Es Node con permisos recortados: no escribe, no lanza procesos y solo lee sus propios archivos. El programa, además, corre
dentro de un procesador emulado, que no tiene por dónde salir. Si tarda de más o se cierra, se mata y se dice.
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import queue
import re
import shutil
import subprocess
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

from ...core.errors import A3DError
from ...core.runtime import REPO

HOST = Path(__file__).with_name("host")
FRONTEND = REPO / "frontend"
MEMORY_MB = 128
MIN_NODE = (22, 13)


@lru_cache(maxsize=4)
def _version(exe: str) -> tuple[int, ...]:
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20, creationflags=_quiet()).stdout  # noqa: S603
        return tuple(map(int, re.findall(r"\d+", out)[:2]))
    return (0, 0)


def _quiet() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def node() -> str:
    exe = shutil.which("node")
    if exe is None or _version(exe) < MIN_NODE:
        raise A3DError("node_missing", f"Hace falta Node.js {MIN_NODE[0]}.{MIN_NODE[1]} o más nuevo para simular la placa.", status=409,
                       hint="Instálalo desde nodejs.org y vuelve a abrir Agent3D.")
    if not (FRONTEND / "node_modules" / "avr8js").exists():
        raise A3DError("emulator_missing", "Falta el emulador de Arduino.", status=409, hint="Ejecuta `pnpm install` en la carpeta frontend.")
    return exe


class RunnerError(Exception):
    """El proceso no contesta o contestó que algo iba mal. El texto se puede enseñar."""


class Runner:
    def __init__(self, program: bytes, board: str = "arduino:avr:uno") -> None:
        exe = node()
        modules = FRONTEND / "node_modules"
        # pnpm enlaza los paquetes: hay que permitir también la carpeta real a la que apuntan.
        reads = {HOST, FRONTEND / "package.json", modules, (modules / "avr8js").resolve()}
        keep = ("SYSTEMROOT", "SystemRoot", "TEMP", "TMP", "PATH")
        self._proc = subprocess.Popen(  # noqa: S603 - lista de argumentos, sin shell
            [exe, "--permission", *(f"--allow-fs-read={p}" for p in sorted(map(str, reads))), f"--max-old-space-size={MEMORY_MB}", str(HOST / "serve.mjs")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=HOST,
            env={k: os.environ[k] for k in keep if k in os.environ}, creationflags=_quiet())
        self._replies: queue.Queue[bytes | None] = queue.Queue()
        self._errors = b""
        for work in (self._listen, self._grumble):
            threading.Thread(target=work, name="agent3d-placa", daemon=True).start()
        self._waiting = False
        try:
            self._answer(20)
            self._ask({"op": "load", "program": base64.b64encode(program).decode(), "board": board})
            self._answer(10)
        except RunnerError as exc:
            self.close()
            raise A3DError("board_failed", "La placa no pudo arrancar.", details=str(exc), hint="Vuelve a compilar el programa.") from exc

    def _listen(self) -> None:
        assert self._proc.stdout
        for line in self._proc.stdout:
            self._replies.put(line)
        self._replies.put(None)

    def _grumble(self) -> None:
        assert self._proc.stderr
        for line in self._proc.stderr:
            self._errors = (self._errors + line)[-2000:]

    def _ask(self, order: dict[str, Any]) -> None:
        assert self._proc.stdin
        try:
            self._proc.stdin.write(json.dumps(order).encode() + b"\n")
            self._proc.stdin.flush()
        except (OSError, ValueError) as exc:
            raise RunnerError("El proceso de la placa se cerró.") from exc

    def _answer(self, timeout: float) -> dict[str, Any]:
        try:
            line = self._replies.get(timeout=timeout)
        except queue.Empty:
            self.close()
            raise RunnerError("La placa emulada dejó de responder y se ha cerrado.") from None
        if line is None:
            raise RunnerError("El proceso de la placa se cerró. " + self._errors.decode("utf-8", "replace")[-400:].strip())
        reply = json.loads(line)
        if "error" in reply:
            raise RunnerError(reply["error"])
        return reply

    def begin(self, until_us: float, **changes: Any) -> None:
        """Pide un tramo y no espera: la placa y la física avanzan a la vez."""
        self._ask({"op": "run", "until": until_us, **changes})
        self._waiting = True

    def finish(self, timeout: float = 3.0) -> dict[str, Any] | None:
        """Lo que pasó en el tramo pedido, o None si no había ninguno."""
        if not self._waiting:
            return None
        self._waiting = False
        return self._answer(timeout)

    def reset(self) -> None:
        self.finish()
        self._ask({"op": "reset"})
        self._answer(5)

    def close(self) -> None:
        self._waiting = False
        if self._proc.poll() is None:
            self._proc.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                self._proc.wait(2)
