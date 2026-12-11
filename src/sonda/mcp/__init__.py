"""MCP server over stdio: the agent interface to the same engine the CLI and API use.

Seven tools, none of which approves anything (I-9): ``sonda_scan``,
``sonda_ask``, ``sonda_impact``, ``sonda_trace``, ``sonda_verify``,
``sonda_mission_start`` and ``sonda_mission_status``. ``sonda_ask`` returns
evidence, never prose. Every tool returns a JSON string: the payload on
success, or ``{"error": ...}`` on a refused request, so an agent always gets
something parseable and never a guessed answer.

This module imports the services directly, never ``sonda.cli``: the command and
agent surfaces stay independent of each other (AGENTS.md 5.1).
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from sonda import gitio
from sonda.graph import RepositoryMap, build_map, write_map
from sonda.history import analyze_history
from sonda.impact import impact_of
from sonda.ledger import Ledger
from sonda.llm import MODEL_VARIABLE, LlmClient, provider_from_environment
from sonda.missions import Mission, MissionRunner
from sonda.models import Claim
from sonda.scan import scan_repository
from sonda.scan.rules import find_claims
from sonda.trace import trace_path
from sonda.verify import verify_ledger

__all__ = ["build_server", "run"]

_LEDGER_RELATIVE = ".sonda/ledger.sqlite3"
_MAP_RELATIVE = ".sonda/map.json"
_DEFAULT_MODEL = "gpt-4o-mini"
_UNTIL_VALUES = ("net", "proposal", "receipt")


def _json_error(error: BaseException) -> str:
    text = str(error).strip() or type(error).__name__
    return json.dumps({"error": text.splitlines()[0]})


def _scan(path: str) -> str:
    """Scan ``path`` into the ledger and the map, and return the map payload."""
    root = Path(path).resolve()
    if not gitio.is_git_repository(root):
        raise RuntimeError(f"not a git repository: {path}")
    scan = scan_repository(root)
    claims = find_claims(root, scan, now=datetime.now(UTC))
    (root / ".sonda").mkdir(exist_ok=True)
    with Ledger(root / _LEDGER_RELATIVE) as ledger:
        for claim in claims:
            if ledger.get_claim(claim.id) is None:
                ledger.add_claim(claim)
    signals = analyze_history(root)
    repository_map = build_map(root, scan, signals, claims=claims)
    write_map(repository_map, root / _MAP_RELATIVE)
    return repository_map.model_dump_json()


def _state(path: str) -> tuple[Path, RepositoryMap, list[Claim]]:
    """The resolved root, the map and the claims of a repository already scanned."""
    root = Path(path).resolve()
    if not gitio.is_git_repository(root):
        raise RuntimeError(f"not a git repository: {path}")
    ledger_path = root / _LEDGER_RELATIVE
    if not ledger_path.is_file():
        raise RuntimeError(f"no ledger at {ledger_path}; run sonda_scan first")
    with Ledger(ledger_path) as ledger:
        claims = ledger.list_claims()
    map_path = root / _MAP_RELATIVE
    if map_path.is_file():
        repository_map = RepositoryMap.model_validate_json(map_path.read_text(encoding="utf-8"))
    else:
        repository_map = build_map(
            root, scan_repository(root), analyze_history(root), claims=claims
        )
    return root, repository_map, claims


def _ask(node: str, path: str) -> str:
    """The claims anchored to ``node``, the evidence, never an explanation."""
    _, _, claims = _state(path)
    matches = [claim for claim in claims if any(anchor.path == node for anchor in claim.anchors)]
    return json.dumps([claim.model_dump(mode="json") for claim in matches])


def _impact(target: str, path: str) -> str:
    _, repository_map, _ = _state(path)
    return impact_of(repository_map, target).model_dump_json()


def _trace(entry: str, path: str) -> str:
    root, repository_map, claims = _state(path)
    return trace_path(root, repository_map, entry, claims=claims).model_dump_json()


def _verify(path: str, base_ref: str) -> str:
    root = Path(path).resolve()
    ledger_path = root / _LEDGER_RELATIVE
    if not ledger_path.is_file():
        raise RuntimeError(f"no ledger at {ledger_path}; run sonda_scan first")
    with Ledger(ledger_path) as ledger:
        return verify_ledger(root, ledger).model_dump_json()


def _mission_start(intent: str, path: str, until: str) -> str:
    if until not in _UNTIL_VALUES:
        raise RuntimeError(f"invalid until {until!r}: expected net, proposal or receipt")
    root = Path(path).resolve()
    llm = LlmClient(
        provider=provider_from_environment(),
        model=os.environ.get(MODEL_VARIABLE, _DEFAULT_MODEL),
    )
    (root / ".sonda").mkdir(exist_ok=True)
    with Ledger(root / _LEDGER_RELATIVE) as ledger:
        runner = MissionRunner(root, ledger=ledger, llm=llm)
        mission = runner.start(intent, until=until)
    return mission.model_dump_json()


def _mission_status(mission_id: str, path: str) -> str:
    root = Path(path).resolve()
    runner = MissionRunner(root, ledger=Ledger(root / _LEDGER_RELATIVE), llm=None)
    mission: Mission | None = runner.get(mission_id)
    if mission is None:
        raise RuntimeError(f"unknown mission {mission_id}")
    return mission.model_dump_json()


def build_server() -> MCPServer:
    """The MCP server with the seven tools and no approval tool (I-9)."""
    server = MCPServer("sonda")

    @server.tool()
    def sonda_scan(path: str = ".") -> str:
        """Scan a git repository into the evidence ledger and the map, and return the map."""
        try:
            return _scan(path)
        except Exception as error:  # noqa: BLE001  # a tool must answer JSON, never crash
            return _json_error(error)

    @server.tool()
    def sonda_ask(node: str, path: str = ".") -> str:
        """Return the claims anchored to a node: evidence, never prose."""
        try:
            return _ask(node, path)
        except Exception as error:  # noqa: BLE001  # a tool must answer JSON, never crash
            return _json_error(error)

    @server.tool()
    def sonda_impact(target: str, path: str = ".") -> str:
        """Return the blast radius of a node: dependents, co-change and covering tests."""
        try:
            return _impact(target, path)
        except Exception as error:  # noqa: BLE001  # a tool must answer JSON, never crash
            return _json_error(error)

    @server.tool()
    def sonda_trace(entry: str, path: str = ".") -> str:
        """Return the flight trace from an entry point to persistence."""
        try:
            return _trace(entry, path)
        except Exception as error:  # noqa: BLE001  # a tool must answer JSON, never crash
            return _json_error(error)

    @server.tool()
    def sonda_verify(path: str = ".", base_ref: str = "HEAD") -> str:
        """Return the freshness of every anchored claim in the ledger."""
        try:
            return _verify(path, base_ref)
        except Exception as error:  # noqa: BLE001  # a tool must answer JSON, never crash
            return _json_error(error)

    @server.tool()
    def sonda_mission_start(intent: str, path: str = ".", until: str = "receipt") -> str:
        """Start a mission from an intent; it stops at the approval gate (I-9)."""
        try:
            return _mission_start(intent, path, until)
        except Exception as error:  # noqa: BLE001  # a tool must answer JSON, never crash
            return _json_error(error)

    @server.tool()
    def sonda_mission_status(mission_id: str, path: str = ".") -> str:
        """Return the record of one mission."""
        try:
            return _mission_status(mission_id, path)
        except Exception as error:  # noqa: BLE001  # a tool must answer JSON, never crash
            return _json_error(error)

    return server


def run() -> None:
    """Start the MCP server over stdio and block until the client disconnects."""
    build_server().run()
