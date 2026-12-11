"""The MCP server: seven tools, no approval, evidence not prose (I-9)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from mcp.types import CallToolResult, TextContent
from tests import support_repos

from sonda.mcp import build_server


def _tool_names() -> list[str]:
    return [tool.name for tool in asyncio.run(build_server().list_tools())]


def _call(name: str, arguments: dict[str, str]) -> str:
    result = asyncio.run(build_server().call_tool(name, arguments))
    assert isinstance(result, CallToolResult)
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


def test_list_tools_exposes_the_seven_tools_and_no_approval() -> None:
    names = _tool_names()

    assert names == [
        "sonda_scan",
        "sonda_ask",
        "sonda_impact",
        "sonda_trace",
        "sonda_verify",
        "sonda_mission_start",
        "sonda_mission_status",
    ]
    assert not any("approve" in name or "discard" in name for name in names)


def test_a_tool_refuses_with_a_json_error_instead_of_crashing() -> None:
    payload = _call("sonda_impact", {"target": "x", "path": "C:/nonexistent"})

    assert json.loads(payload) == {"error": "not a git repository: C:/nonexistent"}


def test_sonda_scan_returns_the_map_json(tmp_path: Path) -> None:
    repo = support_repos.passing_python_repo(tmp_path / "repo")

    payload = _call("sonda_scan", {"path": str(repo)})

    parsed = json.loads(payload)
    assert parsed["nodes"]
    assert parsed["head_commit"]
