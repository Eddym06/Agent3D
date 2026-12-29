"""Todo lo que la IA necesita para trabajar como una persona: herramientas, vista y cursor."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import Field

from ...core.bus import Params
from ...core.errors import A3DError
from . import cursor, mcp_server, presence
from .capture import open_image, store_image
from .tools import Format, call_tool, definitions

if TYPE_CHECKING:
    from ...core.runtime import Runtime

router = APIRouter()


def setup(rt: Runtime) -> None:
    cursor.install(rt)
    mcp_server.install(rt)
    presence.install(rt)


class CallBody(Params):
    name: str = Field(description="Nombre de la herramienta, por ejemplo project_get_state")
    arguments: dict[str, Any] = {}
    wait: float = Field(45, ge=0, le=120, description="Segundos de espera si es un cálculo largo")


@router.get("/tools")
def tools(request: Request, format: Format = "openai") -> list[dict[str, Any]]:
    """Definiciones para function calling, listas para pasar a la API del modelo."""
    presence.listed(request.app.state.runtime)
    return definitions(format)


@router.get("/presence")
def here(request: Request) -> dict[str, Any]:
    """Si hay una IA trabajando y lo último que ha dicho."""
    return presence.of(request.app.state.runtime).state()


@router.post("/call")
async def call(body: CallBody, request: Request) -> dict[str, Any]:
    """Ejecuta una herramienta. Siempre 200: mira `ok`."""
    return await run_in_threadpool(call_tool, request.app.state.runtime, body.name, body.arguments, body.wait)


@router.post("/arrived/{intent}")
def arrived(intent: str, request: Request, hidden: bool = False) -> None:
    cursor.arrived(request.app.state.runtime, intent, hidden)


@router.post("/captures/{cid}")
async def receive(cid: str, request: Request) -> None:
    if int(request.headers.get("content-length") or 0) > 40_000_000:
        raise A3DError("file_too_large", "La captura es demasiado grande.", status=413)
    await run_in_threadpool(store_image, request.app.state.runtime, cid, await request.body())


@router.get("/captures/{cid}.png")
def image(cid: str, request: Request) -> FileResponse:
    return FileResponse(open_image(request.app.state.runtime, cid), media_type="image/png")
