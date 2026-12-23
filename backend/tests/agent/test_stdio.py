from __future__ import annotations

import sys

import anyio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


def test_bridge_explains_when_agent3d_is_closed():
    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "agent3d.cli", "mcp", "--url", "http://127.0.0.1:9"])
        async with stdio_client(params) as (read, write), ClientSession(read, write) as s:
            await s.initialize()
            assert "agent_look" in {t.name for t in (await s.list_tools()).tools}
            out = await s.call_tool("project_get_state", {})
            assert out.is_error and "agent3d serve" in out.content[0].text

    anyio.run(go)
