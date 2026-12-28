"""La puerta para el móvil: otro servidor, aparte de Agent3D, que solo enseña. No acepta órdenes, pide un enlace secreto y se cierra sola.

Escucha en una sola dirección de la red de casa. El mismo puerto atiende http y https: el iPhone baja su archivo por http, y en Android la cámara del navegador exige https.
"""

from __future__ import annotations

import datetime as dt
import hmac
import ipaddress
import json
import re
import secrets
import socket
import ssl
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

PORT = 8170  # Fijo si está libre: así el móvil recuerda que ya aceptó el certificado
IDLE = 30 * 60
TYPES = {".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".wasm": "application/wasm", ".svg": "image/svg+xml", ".glb": "model/gltf-binary"}


def address() -> str | None:
    """La dirección de este equipo en su red. No envía nada: solo pregunta por qué tarjeta saldría."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
        except OSError:
            return None
        found = str(s.getsockname()[0])
    return None if ipaddress.ip_address(found).is_loopback else found


def certificate(folder: Path, ip: str) -> Path:
    """Un certificado propio para esta dirección. Se guarda para no pedirle a la persona que lo acepte cada vez."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    file, now = folder / f"movil-{ip.replace('.', '-').replace(':', '-')}.pem", dt.datetime.now(dt.UTC)
    if file.is_file():
        try:
            if x509.load_pem_x509_certificate(file.read_bytes()).not_valid_after_utc > now + dt.timedelta(days=2):
                return file
        except ValueError:
            pass
    key, name = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Agent3D")])
    made = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=300))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True).sign(key, hashes.SHA256()))
    folder.mkdir(parents=True, exist_ok=True)
    file.write_bytes(made.public_bytes(serialization.Encoding.PEM)
                     + key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return file


class Door:
    def __init__(self, ip: str, folder: Path, web: Path, show: dict[str, Callable[[], tuple[bytes, str]]], tell: Callable[[int], None], ended: Callable[[], None]) -> None:
        self.ip, self.web, self.show, self.tell, self.ended = ip, web.resolve(), show, tell, ended
        self.token = secrets.token_urlsafe(12)
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.load_cert_chain(certificate(folder, ip))
        self.touched, self.phones, self.open = time.monotonic(), {}, True
        self._lock = threading.Lock()
        handler = type("Handler", (_Handler,), {"door": self})
        try:
            self.server = _Server((ip, PORT), handler)
        except OSError:
            self.server = _Server((ip, 0), handler)
        self.port = int(self.server.server_address[1])
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.2}, name="agent3d-movil", daemon=True).start()
        threading.Thread(target=self._watch, name="agent3d-movil-reloj", daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://{self.ip}:{self.port}/{self.token}/"

    def seen(self, who: str) -> None:
        self.touched = time.monotonic()
        with self._lock:
            new = who not in self.phones
            self.phones[who] = self.touched
        if new:
            self.tell(len(self.phones))

    def _watch(self) -> None:
        while self.open:
            time.sleep(1)
            now = time.monotonic()
            with self._lock:
                gone = [k for k, t in self.phones.items() if now - t > 15]
                for k in gone:
                    del self.phones[k]
            if gone and self.open:
                self.tell(len(self.phones))
            if now - self.touched > IDLE:
                self.close()

    def close(self) -> None:
        with self._lock:
            if not self.open:
                return
            self.open = False
        self.server.shutdown()
        self.server.server_close()
        self.ended()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # En Windows dejaría que otro programa ocupara el mismo puerto

    def handle_error(self, request: Any, client_address: Any) -> None:
        pass  # Un móvil que se va a medias no es un fallo


class _Handler(BaseHTTPRequestHandler):
    door: Door
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "Agent3D", ""
    timeout = 20

    def setup(self) -> None:
        self.request.settimeout(self.timeout)
        if self.request.recv(1, socket.MSG_PEEK) == b"\x16":
            self.request = self.door.tls.wrap_socket(self.request, server_side=True)
        super().setup()

    def log_message(self, *_: Any) -> None:
        pass

    def _send(self, status: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8", cache: str = "no-store") -> None:
        self.send_response(status)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": cache, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self) -> None:  # noqa: N802  lo exige http.server
        self.do_GET()

    def do_GET(self) -> None:  # noqa: N802
        door, path = self.door, self.path.split("?")[0]
        if not door.open:
            self.close_connection = True
            return
        if asset := re.fullmatch(r"/assets/([\w-][\w.-]*)", path):  # La web de Agent3D, que es pública
            file = door.web / "assets" / asset[1]
            if file.suffix in TYPES and file.is_file():
                return self._send(200, file.read_bytes(), TYPES[file.suffix], "public, max-age=31536000, immutable")
        found = re.fullmatch(r"/([\w-]+)/([\w.]*)", path)
        if not found or not hmac.compare_digest(found[1], door.token):
            return self._send(404, "Este enlace ya no vale. Pide otro código en Agent3D.".encode())
        door.seen(self.client_address[0])
        if not found[2]:
            return self._send(200, (door.web / "movil.html").read_bytes(), "text/html; charset=utf-8")
        if make := door.show.get(found[2]):
            try:
                body, kind = make()
            except Exception as exc:  # El móvil enseña el motivo
                return self._send(500, json.dumps({"error": str(exc)[:200]}).encode(), "application/json")
            return self._send(200, body, kind)
        self._send(404)
