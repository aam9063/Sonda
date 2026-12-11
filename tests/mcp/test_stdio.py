"""The MCP server over stdio, the way an external agent (Claude Code, gentle-shell) sees it."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import CallToolResult, TextContent
from tests import support_repos

from mcp import ClientSession

_TOOL_NAMES = {
    "sonda_scan",
    "sonda_ask",
    "sonda_impact",
    "sonda_trace",
    "sonda_verify",
    "sonda_mission_start",
    "sonda_mission_status",
}


def test_sonda_mcp_serves_over_stdio(tmp_path: Path) -> None:
    repo = support_repos.passing_python_repo(tmp_path / "repo")

    async def smoke() -> None:
        params = StdioServerParameters(command=sys.executable, args=["-m", "sonda.mcp"])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await asyncio.wait_for(session.initialize(), timeout=30)
                tools = await asyncio.wait_for(session.list_tools(), timeout=30)
                assert {tool.name for tool in tools.tools} == _TOOL_NAMES
                result = await asyncio.wait_for(
                    session.call_tool("sonda_scan", {"path": str(repo)}),
                    timeout=120,
                )
                assert isinstance(result, CallToolResult)
                block = result.content[0]
                assert isinstance(block, TextContent)
                payload = json.loads(block.text)
                assert payload["nodes"]
                assert payload["head_commit"]

    asyncio.run(smoke())
