"""Factories and helpers for verify tests.

Anchor hashes are computed the way capture must read files: UTF-8 without a
BOM, newlines untouched, lines counted the way ``hash_lines`` counts them.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sonda.ledger import Ledger
from sonda.models import (
    Anchor,
    Claim,
    ClaimKind,
    ClaimTag,
    Freshness,
    Run,
    hash_lines,
)

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


@pytest.fixture
def write_file() -> Callable[[Path, str, str], None]:
    def _write(root: Path, relpath: str, text: str) -> None:
        target = root / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))

    return _write


@pytest.fixture
def anchor_hash() -> Callable[[Path, str, int, int], str]:
    def _hash(root: Path, relpath: str, start_line: int, end_line: int) -> str:
        with (root / relpath).open("r", encoding="utf-8-sig", newline="") as stream:
            return hash_lines(stream.read(), start_line, end_line)

    return _hash


@pytest.fixture
def make_run() -> Callable[..., Run]:
    def _make(run_id: str = "run-1") -> Run:
        return Run(
            id=run_id,
            argv=["pytest", "-q"],
            cwd="/repo",
            exit_code=0,
            stdout_sha256="a" * 64,
            stdout_excerpt="1 passed",
            duration_ms=100,
            started_at=NOW,
        )

    return _make


@pytest.fixture
def make_claim() -> Callable[..., Claim]:
    def _make(
        claim_id: str = "claim-1",
        kind: ClaimKind = "entry_point",
        statement: str = "src/app/main.py defines GET /health",
        tag: ClaimTag = "inferred",
        basis: str = "rule:fastapi-routes",
        anchors: list[Anchor] | None = None,
        run_ids: list[str] | None = None,
        freshness: Freshness = "fresh",
    ) -> Claim:
        return Claim(
            id=claim_id,
            kind=kind,
            statement=statement,
            tag=tag,
            basis=basis,
            anchors=anchors if anchors is not None else [],
            run_ids=run_ids if run_ids is not None else [],
            freshness=freshness,
            created_at=NOW,
        )

    return _make


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    with Ledger(tmp_path / "evidence.sqlite3") as opened:
        yield opened
