"""MCP sobre la misma fuente de herramientas: en el propio servidor (/mcp) y por stdio como puente."""

from __future__ import annotations

import base64
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mcp.server import Server
from mcp.types import CallToolResult, Icon, ImageContent, ListToolsResult, TextContent, Tool

from ... import __version__

if TYPE_CHECKING:
    from ...core.runtime import Runtime

INSTRUCTIONS = """Agent3D: visor, ensamblador y simulador 3D compartido en vivo con el usuario.
Empieza por project_get_state. Unidades: mm, grados, kg, N, N·m, MPa; Z hacia arriba.
Si te piden crear algo: pregunta qué tiene que hacer, escribe un plan con qué lo mueve, qué lo alimenta y qué sujeta cada pieza, constrúyelo de dentro afuera con forge (tema biblioteca: componentes y mecanismos hechos) y pruébalo en marcha antes de darlo por terminado.
Mientras el proyecto esté vacío, cuenta en pantalla qué preparas con view(do="say").
Tras cada cambio importante usa agent_look y comprueba el resultado. Todo cambio del proyecto se deshace con project_history(do="undo").
Cuando ya sepas los pasos, mándalos juntos con batch; `look: true` devuelve la imagen en la misma llamada.
Si trabajáis varias IA a la vez, entra con team(do="join") y pon tu nombre en `as` en cada llamada. Si trabajas sola, no uses ninguno de los dos.
Los resultados con draft=true son aproximados: dilo. Ninguna simulación certifica que una pieza sea segura."""

Lister = Callable[[], Awaitable[list[dict[str, Any]]]]
Caller = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


def logo() -> Icon:
    """El mismo de frontend/public/icon.svg, para que el programa de la IA lo ponga junto al nombre."""
    raw = Path(__file__).with_name("icon.svg").read_bytes()
    return Icon(src="data:image/svg+xml;base64," + base64.b64encode(raw).decode(), mime_type="image/svg+xml", sizes=["any"])


def build(lister: Lister, caller: Caller) -> Server[Any]:
    async def on_list(_ctx: Any, _params: Any) -> ListToolsResult:
        return ListToolsResult(tools=[Tool.model_validate(t) for t in await lister()])

    async def on_call(_ctx: Any, params: Any) -> CallToolResult:
        out = await caller(params.name, params.arguments or {})
        body = {k: v for k, v in out.items() if k not in ("images", "ok") and v is not None}
        content: list[Any] = [TextContent(type="text", text=json.dumps(body, ensure_ascii=False))]
        content += [ImageContent(type="image", data=i["data"], mimeType=i["mime"]) for i in out.get("images", [])]
        return CallToolResult(content=content, isError=not out["ok"])

    return Server("agent3d", version=__version__, title="Agent3D", instructions=INSTRUCTIONS, icons=[logo()],
                  on_list_tools=on_list, on_call_tool=on_call)


def install(rt: Runtime) -> None:
    """Monta /mcp (Streamable HTTP) en el servidor de Agent3D."""
    from anyio.to_thread import run_sync

    from . import presence
    from .tools import call_tool, definitions

    async def lister() -> list[dict[str, Any]]:
        presence.listed(rt)
        return definitions("mcp")

    async def caller(name: str, args: dict[str, Any]) -> dict[str, Any]:
        return await run_sync(call_tool, rt, name, args)

    server = build(lister, caller)
    rt.mounts["/mcp"] = server.streamable_http_app(streamable_http_path="/")
    rt.lifespans.append(lambda: server.session_manager.run())


def local_definitions() -> list[dict[str, Any]]:
    import importlib
    import pkgutil

    from ... import plugins
    from .tools import definitions

    for info in pkgutil.iter_modules(plugins.__path__):
        importlib.import_module(f"{plugins.__name__}.{info.name}")
    return definitions("mcp")


def run_stdio(url: str) -> None:
    """Puente stdio: habla con el Agent3D abierto, para compartir pantalla y estado con el usuario."""
    import logging

    import anyio
    import anyio.to_thread
    import httpx
    from mcp.server.stdio import stdio_server

    logging.getLogger("httpx").setLevel(logging.WARNING)
    offline = {"ok": False, "images": [], "error": {
        "code": "offline", "message": f"Agent3D no responde en {url}.",
        "hint": "Pide al usuario que lo abra con: agent3d serve"}}

    async def main() -> None:
        async with httpx.AsyncClient(base_url=url, timeout=180) as http:
            async def lister() -> list[dict[str, Any]]:
                try:
                    return (await http.get("/api/x/agent/tools", params={"format": "mcp"})).raise_for_status().json()
                except httpx.HTTPError:
                    # Agent3D cerrado: las definiciones salen de la misma fuente y cada llamada dirá cómo abrirlo.
                    return await anyio.to_thread.run_sync(local_definitions)

            async def caller(name: str, args: dict[str, Any]) -> dict[str, Any]:
                try:
                    r = await http.post("/api/x/agent/call", json={"name": name, "arguments": args})
                    return r.raise_for_status().json()
                except httpx.HTTPError:
                    return offline

            server = build(lister, caller)
            async with stdio_server() as (read, write):
                await server.run(read, write, server.create_initialization_options())

    anyio.run(main)


