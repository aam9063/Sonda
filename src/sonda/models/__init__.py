"""Shared pydantic schemas: the only contract between surfaces.

Engine, API, CLI, MCP and the UI exchange data through these models. This
module imports nothing else from `sonda`.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ClaimKind = Literal[
    "entry_point",
    "edge",
    "persistence",
    "test_location",
    "owner",
    "risk",
    "behavior",
    "note",
]
ClaimTag = Literal["confirmed", "inferred", "unverified"]
Freshness = Literal["fresh", "stale", "missing"]


class Anchor(BaseModel):
    """Exact source lines a claim is pinned to."""

    path: str  # relative to repo root
    start_line: int
    end_line: int
    content_sha256: str  # hash of the exact lines at capture time
    commit: str  # HEAD when captured


class Claim(BaseModel):
    """A single statement the engine makes about a repository."""

    id: str
    kind: ClaimKind
    statement: str
    tag: ClaimTag
    basis: str  # "rule:<rule_id>" | "command:<run_id>" | "llm:<call_id>"
    anchors: list[Anchor] = Field(default_factory=list[Anchor])
    run_ids: list[str] = Field(default_factory=list[str])
    freshness: Freshness
    created_at: datetime
    verified_at: datetime | None = None


class Run(BaseModel):
    """Recorded command evidence."""

    id: str
    argv: list[str]
    cwd: str
    exit_code: int
    stdout_sha256: str
    stdout_excerpt: str  # secrets redacted
    stderr_excerpt: str = ""  # secrets redacted
    duration_ms: int
    started_at: datetime


class CoverageLimit(BaseModel):
    """A search that found nothing, recorded as a boundary, not as evidence (I-8)."""

    scope: str
    reason: str
    created_at: datetime


def hash_lines(text: str, start_line: int, end_line: int) -> str:
    """Return the SHA-256 of the exact lines ``start_line`` to ``end_line`` of ``text``.

    Lines are 1-based and inclusive, delimited by ``\\n``. Each selected line
    keeps its terminating newline, except the final line of ``text``, which may
    end at EOF. Raises ``ValueError`` when the range does not exist in ``text``.
    """
    lines = text.split("\n")
    if not text:
        message = "cannot hash lines of an empty text"
        raise ValueError(message)
    if start_line < 1 or end_line < start_line or end_line > len(lines):
        message = f"invalid line range {start_line}-{end_line} for text with {len(lines)} line(s)"
        raise ValueError(message)
    selected: list[str] = []
    for index in range(start_line - 1, end_line):
        newline = "\n" if index < len(lines) - 1 else ""
        selected.append(lines[index] + newline)
    return hashlib.sha256("".join(selected).encode("utf-8")).hexdigest()


__all__ = [
    "Anchor",
    "Claim",
    "ClaimKind",
    "ClaimTag",
    "CoverageLimit",
    "Edge",
    "EdgeKind",
    "Freshness",
    "Node",
    "Ring",
    "Run",
    "ScanOutput",
    "hash_lines",
]


Ring = Literal[1, 2, 3, 4]
EdgeKind = Literal["import", "call", "route", "cochange", "covers"]


class Node(BaseModel):
    """One file on the radar map, with its ring, churn and risk."""

    id: str
    path: str
    lang: str
    ring: Ring
    ring_claim_id: str = ""
    churn_90d: int = 0
    owners: list[str] = Field(default_factory=list[str])
    risk_score: float = 0.0


class Edge(BaseModel):
    """One directed relationship between two nodes of the map."""

    src: str
    dst: str
    kind: EdgeKind
    weight: float = 1.0
    claim_id: str = ""


class ScanOutput(BaseModel):
    """JSON payload of ``sonda scan --json``: one run, its counts and its artifacts.

    ``artifacts`` are repository-relative posix paths under ``<repo>/.sonda/``;
    ``claims_by_tag`` counts the claims the run found and ``coverage_limits``
    the empty searches it recorded (I-8).
    """

    repo_root: str
    head_commit: str
    claims_by_tag: dict[ClaimTag, int]
    coverage_limits: int
    files: int
    nodes: int
    edges: int
    parse_failures: int
    artifacts: list[str]
