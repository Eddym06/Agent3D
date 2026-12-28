"""API HTTP + WebSocket. Toda modificación entra por POST /api/commands/{nombre}."""

from __future__ import annotations

import contextlib
import logging
import os
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import anyio
import anyio.abc
from fastapi import FastAPI, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..core.bus import registry
from ..core.errors import A3DError
from ..core.models import AppState, CommandRequest, CommandResponse, Event
from ..core.project import new_id
from ..core.runtime import REPO, Runtime

log = logging.getLogger("agent3d.api")
UPLOADS = {".step", ".stp", ".a3d", ".json", ".xml", ".urdf", ".csv", ".zip", ".kicad_pcb", ".kicad_sch", ".stl", ".3mf", ".gcode", ".nc", ".cnc", ".ngc", ".tap"}
MAX_UPLOAD = 600 * 1024 * 1024
LOCAL = {"127.0.0.1", "localhost", "::1", "testserver"}


def trusted(headers: Any) -> bool:
    """El servidor es local: solo admite órdenes de su propia página (Origin igual a Host) y con un nombre conocido (Host)."""
    allowed = LOCAL | {h for h in os.environ.get("AGENT3D_HOSTS", "").split(",") if h}
    try:
        host = urlparse("//" + (headers.get("host") or ""))
        origin = urlparse(headers.get("origin") or "")
        if host.hostname not in allowed:
            return False
        if headers.get("origin") is None:
            return True
        usual = {"http": 80, "https": 443}.get(origin.scheme)  # Sin puerto escrito, el de siempre
        return origin.hostname == host.hostname and (origin.port or usual) == (host.port or usual)
    except ValueError:  # Un puerto que no es un número
        return False


class Web(StaticFiles):
    """La interfaz. La página se pregunta cada vez: si no, tras actualizar, el navegador seguiría con la anterior."""

    async def get_response(self, path: str, scope: Any) -> Any:
        response = await super().get_response(path, scope)
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers["cache-control"] = "no-cache"
        return response


def create_app(runtime: Runtime | None = None) -> FastAPI:
    rt = runtime or Runtime()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        rt.rescue.start()
        async with contextlib.AsyncExitStack() as stack:
            for start in rt.lifespans:
                await stack.enter_async_context(start())
            yield
        rt.close()

    app = FastAPI(title="Agent3D", version=__version__, lifespan=lifespan, docs_url="/api/docs",
                  openapi_url="/api/openapi.json", redoc_url=None)
    app.state.runtime = rt

    @app.middleware("http")
    async def guard(request: Request, call_next: Any) -> Response:
        if not trusted(request.headers):
            return JSONResponse({"error": {"code": "forbidden", "message": "Origen no permitido."}}, 403)
        return await call_next(request)

    @app.exception_handler(A3DError)
    async def on_error(_: Request, exc: A3DError) -> JSONResponse:
        return JSONResponse({"error": exc.to_dict()}, exc.status)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": not rt.plugin_errors, "version": __version__, "plugin_errors": rt.plugin_errors,
                "clients": rt.hub.clients}

    @app.get("/api/state")
    def state() -> AppState:
        return rt.state()

    @app.get("/api/commands")
    def commands() -> list[dict[str, Any]]:
        return [s.describe() for s in registry.all()]

    @app.post("/api/commands/{name}")
    async def run(name: str, body: CommandRequest) -> CommandResponse:
        # Siempre 200 con ok=false en errores esperados: el cliente y la IA leen `error`, no el código HTTP.
        return await run_in_threadpool(rt.bus.execute, name, body.params, actor=body.actor,
                                       confirmed=body.confirmed, client=body.client, by=body.by)

    @app.get("/api/geometry/{gid}/mesh")
    def mesh(gid: str, quality: str = "normal") -> Response:
        data = rt.project.geometry.mesh(gid, quality).encode()
        return Response(data, media_type="application/octet-stream",
                        headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @app.post("/api/files")
    async def upload(file: UploadFile) -> dict[str, Any]:
        """Sube un archivo y devuelve la ruta que aceptan los comandos de importar y abrir."""
        name = Path(file.filename or "").name
        suffix = Path(name).suffix.lower()
        if suffix not in UPLOADS:
            raise A3DError("file_type", f"No se admiten archivos «{suffix or 'sin extensión'}».",
                           hint="Formatos: " + ", ".join(sorted(UPLOADS)))
        stem = re.sub(r"[^\w\- ]+", "_", Path(name).stem)[:80] or "archivo"
        folder = rt.home / "subidas" / new_id("u")
        folder.mkdir()
        target = folder / f"{stem}{suffix}"
        size = 0
        with target.open("wb") as out:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    out.close()
                    target.unlink()
                    folder.rmdir()
                    raise A3DError("file_too_large", "El archivo supera 600 MB.", status=413)
                await run_in_threadpool(out.write, chunk)
        return {"path": str(target), "name": target.name, "bytes": size}

    @app.get("/api/files/{path:path}")
    def download(path: str) -> FileResponse:
        """Descarga un archivo de la carpeta de exportes."""
        base = (rt.home / "exportes").resolve()
        target = (base / path).resolve()
        if not target.is_relative_to(base) or not target.is_file():
            raise A3DError("file_not_found", "Ese archivo no existe.", status=404)
        return FileResponse(target, filename=target.name)

    @app.websocket("/api/events")
    async def events(ws: WebSocket) -> None:
        if not trusted(ws.headers):
            await ws.close(4403)
            return
        await ws.accept()
        token, queue = rt.hub.subscribe()

        async def pump() -> None:
            state = await run_in_threadpool(rt.state)
            hello = Event(seq=rt.hub.seq, type="hello", time=time.time(), data={"state": state.model_dump()})
            await ws.send_text(hello.model_dump_json())
            while (event := await queue.get()) is not None:
                await ws.send_text(event.model_dump_json())
            await ws.close(4408)

        async def until_closed(group: anyio.abc.TaskGroup) -> None:
            with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                while True:
                    await ws.receive_text()  # El cliente no envía nada útil; solo se detecta el cierre.
            group.cancel_scope.cancel()

        try:
            async with anyio.create_task_group() as group:
                group.start_soon(until_closed, group)
                with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                    await pump()
                group.cancel_scope.cancel()
        finally:
            rt.hub.unsubscribe(token)
    for plugin, router in rt.routers.items():
        app.include_router(router, prefix=f"/api/x/{plugin}", tags=[plugin])

    for path, mounted in rt.mounts.items():
        app.mount(path, mounted)

    dist = REPO / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", Web(directory=dist, html=True), name="web")
    return app
