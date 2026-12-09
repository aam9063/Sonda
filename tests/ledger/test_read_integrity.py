"""Read-path integrity: a corrupted row must never masquerade as evidence."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sonda.ledger import Ledger, LedgerViolationError
from sonda.models import Anchor, Claim, ClaimTag, hash_lines

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def claim_of(
    claim_id: str, tag: ClaimTag = "inferred", basis: str = "rule:fastapi-routes"
) -> Claim:
    return Claim(
        id=claim_id,
        kind="entry_point",
        statement="src/app/main.py defines GET /health",
        tag=tag,
        basis=basis,
        anchors=[
            Anchor(
                path="src/app/main.py",
                start_line=1,
                end_line=3,
                content_sha256="0" * 64,
                commit="0" * 40,
            )
        ],
        freshness="fresh",
        created_at=NOW,
    )


def poison(database: Path, statement: str, parameters: tuple[object, ...]) -> None:
    with sqlite3.connect(database) as raw:
        raw.execute(statement, parameters)


def test_confirmed_claim_with_llm_basis_is_rejected_on_read(tmp_path: Path) -> None:
    database = tmp_path / "ledger.sqlite3"
    with Ledger(database) as ledger:
        ledger.add_claim(claim_of("evil", tag="confirmed"))

    poison(database, "UPDATE claims SET basis = 'llm:call-7' WHERE id = 'evil'", ())

    with Ledger(database) as ledger, pytest.raises(LedgerViolationError, match="I-1"):
        ledger.get_claim("evil")


def test_corrupt_row_is_named_instead_of_crashing_the_book(tmp_path: Path) -> None:
    database = tmp_path / "ledger.sqlite3"
    with Ledger(database) as ledger:
        ledger.add_claim(claim_of("healthy"))
        ledger.add_claim(claim_of("poisoned"))

    poison(database, "UPDATE claims SET freshness = 'HOT' WHERE id = 'poisoned'", ())

    with Ledger(database) as ledger:
        with pytest.raises(LedgerViolationError, match="poisoned"):
            ledger.list_claims()
        with pytest.raises(LedgerViolationError, match="poisoned"):
            ledger.export_jsonl(tmp_path / "ledger.jsonl")


def test_whitespace_only_reference_is_rejected(tmp_path: Path) -> None:
    with Ledger(tmp_path / "ledger.sqlite3") as ledger:
        for index, basis in enumerate(("rule:   ", "rule:\t", "rule: fastapi-routes", "command: ")):
            with pytest.raises(LedgerViolationError, match="basis"):
                ledger.add_claim(claim_of(f"claim-{index}", basis=basis))


def test_duplicate_and_other_integrity_errors_are_distinguished(tmp_path: Path) -> None:
    with Ledger(tmp_path / "ledger.sqlite3") as ledger:
        claim = claim_of("claim-1")
        ledger.add_claim(claim)

        with pytest.raises(LedgerViolationError, match="already exists"):
            ledger.add_claim(claim)

        broken = claim.model_copy(deep=True)
        broken.anchors[0].path = None  # type: ignore[assignment]  # NOT NULL violation on purpose
        broken.id = "claim-2"

        with pytest.raises(LedgerViolationError) as failure:
            ledger.add_claim(broken)

        assert "already exists" not in str(failure.value)
        assert "claim-2" in str(failure.value)


def test_hash_lines_rejects_an_empty_text() -> None:
    with pytest.raises(ValueError, match="empty"):
        hash_lines("", 1, 1)
