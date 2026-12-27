"""La página que sirve una placa con Wi-Fi emulado, abierta en este equipo y en ninguno más.

El navegador habla con 127.0.0.1 en un puerto libre, y de ahí los bytes van al programa por el mismo tubo que lo demás: el
emulador no tiene red de verdad y el programa no puede llamar a nadie. La página es código ajeno: se le pone una política
que solo le deja hablar consigo misma, para que no pueda dar órdenes a Agent3D ni sacar nada fuera.
"""

from __future__ import annotations

import base64
import contextlib
import json
import queue
import re
import select
import socket
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ...core.errors import A3DError

WIFI: dict[str, Any] = json.loads((Path(__file__).with_name("host") / "wifi.json").read_text("utf-8"))
POLICY = "default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; connect-src 'self'; form-action 'self'; base-uri 'self'; frame-ancestors 'none'"
HEAD = re.compile(rb"\r?\n\r?\n")
MAX_HEAD, MAX_BODY = 32_768, 2_000_000
STEP = 0.05  # s que se deja correr la simulación cada vez que se espera algo del programa
PATIENCE = 20.0  # s sin que el programa diga nada
_PORT = re.compile(r"\b(?:WebServer|AsyncWebServer|WiFiServer|NetworkServer)\s+\w+\s*[({]\s*(\d{1,5})")


def port_of(files: dict[str, str]) -> int:
    """En qué puerto sirve el programa. Si no lo dice claro, el 80, que es el de siempre."""
    found = next((int(m[1]) for text in files.values() if (m := _PORT.search(text))), 80)
    return found if 0 < found < 65536 else 80


class Web:
    """Las conexiones con el programa de una placa. `drive` deja correr un poco el tiempo y dice si se puede seguir."""

    def __init__(self, port: int, drive: Callable[[float], bool]) -> None:
        self.port, self.drive = port, drive
        self.online, self.refused = False, []
        self.ble: str | None = None  # Con qué nombre se anuncia por Bluetooth
        self._heard: dict[int, queue.Queue[dict[str, Any]]] = {}
        self._lock = threading.Lock()
        self._flows: dict[int, queue.Queue[bytes | None]] = {}
        self._orders: dict[str, list[Any]] = {}
        self._last = 0
        self._door: socket.socket | None = None

    # --- Lo que va y viene con la placa, en cada tramo ------------------------------------------

    def take(self) -> dict[str, list[Any]] | None:
        with self._lock:
            out, self._orders = self._orders, {}
        return out or None

    def give(self, news: dict[str, Any]) -> None:
        self.online, self.refused, self.ble = news["online"], news["refused"], news.get("ble")
        with self._lock:
            for flow, kind, data in news["events"]:
                if kind == "ble":
                    if ear := self._heard.get(flow):
                        ear.put(data)
                elif line := self._flows.get(flow):
                    line.put(base64.b64decode(data) if kind == "data" else None)
        if self.online and self._door is None:
            self._open_door()

    def _ask(self, kind: str, what: Any) -> None:
        with self._lock:
            self._orders.setdefault(kind, []).append(what)

    # --- Una conversación -----------------------------------------------------------------------

    def _begin(self) -> tuple[int, queue.Queue[bytes | None]]:
        with self._lock:
            self._last += 1
            line = self._flows[self._last] = queue.Queue()
            self._orders.setdefault("open", []).append([self._last, self.port])
            return self._last, line

    def _say(self, flow: int, data: bytes) -> None:
        self._ask("send", [flow, base64.b64encode(data).decode()])

    def _end(self, flow: int) -> None:
        with self._lock:
            if self._flows.pop(flow, None):
                self._orders.setdefault("close", []).append(flow)

    def _next(self, line: queue.Queue[bytes | None], wait: float = PATIENCE) -> bytes | None:
        """Lo siguiente que diga el programa. b"" si por ahora nada y None si ha colgado."""
        with contextlib.suppress(queue.Empty):
            return line.get_nowait()
        return b"" if wait > 0 and self.drive(STEP) else None

    def request(self, text: str) -> dict[str, Any]:
        """Una petición como la de un navegador: «GET /servo?a=90» o «POST /x cuerpo»."""
        if not self.online:
            raise A3DError("wifi_offline", "La placa no está unida a la red Wi-Fi.", status=409, hint=f"El programa tiene que hacer WiFi.begin(\"{WIFI['ssid']}\", \"{WIFI['password']}\"). Deja correr unos segundos con electronics.read.")
        m = re.fullmatch(r"(?:(GET|POST|PUT|DELETE)\s+)?(/[^\s]*)(?:\s+(.*))?", text.strip(), re.S)
        if not m:
            raise A3DError("params_invalid", "La petición va como «GET /ruta?a=1».", status=422)
        method, path, body = m[1] or "GET", m[2], (m[3] or "").encode()
        extra = f"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {len(body)}\r\n" if body or method != "GET" else ""
        flow, line = self._begin()
        self._say(flow, f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1\r\n{extra}Connection: close\r\n\r\n".encode() + body)
        got, quiet = b"", 0.0
        try:
            while len(got) < MAX_BODY and quiet < PATIENCE:
                piece = self._next(line)
                if piece is None:
                    break
                quiet = 0.0 if piece else quiet + STEP
                got += piece
                if _whole(got):
                    break
        finally:
            self._end(flow)
        if not got.startswith(b"HTTP/"):
            raise A3DError("web_silent", f"Nadie contesta en el puerto {self.port} del programa.", status=409, hint="Mira que llame a server.begin() y, en loop(), a server.handleClient().")
        head, _, rest = _split(got)
        where = re.search(rb"(?im)^location:\s*(\S+)", head)
        return {"status": int(head.split(b" ", 2)[1]), "body": rest.decode("utf-8", "replace")[:4000], **({"location": where[1].decode("latin1")} if where else {})}

    def bluetooth(self, text: str) -> dict[str, Any]:
        """Lo que haría un móvil: «» da la lista de valores, «UUID» lee uno y «UUID 5a» lo escribe en hexadecimal."""
        m = re.fullmatch(r"(?:([0-9a-f]{4}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})(?:\s+((?:[0-9a-f]{2})+))?)?", text.strip().lower())
        if not m:
            raise A3DError("params_invalid", "Para Bluetooth: «UUID» lee y «UUID 5a» escribe esos bytes en hexadecimal. Vacío, la lista.", status=422)
        if self.ble is None:
            raise A3DError("ble_offline", "La placa no se anuncia por Bluetooth.", status=409,
                           hint="El programa tiene que llamar a BLEDevice::startAdvertising(). Deja correr unos segundos con electronics.read. Si se compiló con otra versión de Agent3D, vuelve a compilar.")
        with self._lock:
            self._last += 1
            mine, ear = self._last, queue.Queue[dict[str, Any]]()
            self._heard[mine] = ear
            self._orders.setdefault("ble", []).append({"id": mine, "uuid": m[1], "write": m[2]})
        try:
            quiet = 0.0
            while ear.empty() and quiet < PATIENCE and self.drive(STEP):
                quiet += STEP
            out = {"error": "El programa no contesta por Bluetooth."} if ear.empty() else ear.get()
        finally:
            with self._lock:
                self._heard.pop(mine, None)
        if "error" in out:
            raise A3DError("ble_failed", out["error"], status=409)
        return out

    # --- La puerta para el navegador ------------------------------------------------------------

    @property
    def url(self) -> str | None:
        return f"http://127.0.0.1:{self._door.getsockname()[1]}/" if self._door and self.online else None

    def _open_door(self) -> None:
        self._door = socket.create_server(("127.0.0.1", 0), backlog=16)
        threading.Thread(target=self._attend, args=(self._door,), name="agent3d-web-placa", daemon=True).start()

    def _attend(self, door: socket.socket) -> None:
        while True:
            try:
                conn, _ = door.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), name="agent3d-web-placa", daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        with conn, contextlib.suppress(OSError):
            conn.settimeout(10)
            asked = b""
            while not HEAD.search(asked):
                piece = conn.recv(8192)
                if not piece or len(asked) > MAX_HEAD:
                    return
                asked += piece
            head, gap, rest = _split(asked)
            host = re.search(rb"(?im)^host:\s*([^:\s]+)", head)
            if not host or host[1] not in (b"127.0.0.1", b"localhost"):  # Otra web que hace pasar su nombre por este equipo
                conn.sendall(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
                return
            socketed = re.search(rb"(?im)^upgrade:\s*websocket", head)
            if not socketed:  # Una petición por conexión: así cada respuesta empieza por su cabecera y se le puede poner la política
                head = re.sub(rb"(?im)^connection:.*\r?\n?", b"", head).rstrip() + b"\r\nConnection: close"
            flow, line = self._begin()
            try:
                self._say(flow, head + gap + rest)
                self._relay(conn, flow, line, bool(socketed))
            finally:
                self._end(flow)

    def _relay(self, conn: socket.socket, flow: int, line: queue.Queue[bytes | None], socketed: bool) -> None:
        start: bytes | None = b""  # La respuesta hasta que se ve entera su cabecera
        quiet = time.monotonic()
        while socketed and start is None or time.monotonic() - quiet < PATIENCE:
            while select.select([conn], [], [], 0)[0]:
                more = conn.recv(8192)
                if not more:
                    return
                self._say(flow, more)
            piece = self._next(line)
            if piece is None:
                if start is not None:
                    conn.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/plain; charset=utf-8\r\nConnection: close\r\n\r\n" + b"El programa de la placa no contesta.")
                return
            if not piece:
                continue
            quiet = time.monotonic()
            if start is None:
                conn.sendall(piece)
                continue
            start += piece
            if HEAD.search(start):
                if not start.startswith(b"HTTP/"):
                    return
                head, _, rest = _split(start)
                head = re.sub(rb"(?im)^content-security-policy:.*\r?\n?", b"", head).rstrip()
                conn.sendall(head + b"\r\nContent-Security-Policy: " + POLICY.encode() + b"\r\n\r\n" + rest)
                start = None
            elif len(start) > MAX_HEAD:
                return

    def close(self) -> None:
        door, self._door = self._door, None
        if door:
            with contextlib.suppress(OSError):
                door.close()
        with self._lock:
            for line in self._flows.values():
                line.put(None)


def _split(raw: bytes) -> tuple[bytes, bytes, bytes]:
    gap = HEAD.search(raw)
    return (raw[: gap.start()], gap[0], raw[gap.end():]) if gap else (raw, b"", b"")


def _whole(raw: bytes) -> bool:
    """La respuesta ya está entera, según lo que dice medir."""
    head, gap, rest = _split(raw)
    size = re.search(rb"(?im)^content-length:\s*(\d+)", head)
    return bool(gap and size and len(rest) >= int(size[1]))
