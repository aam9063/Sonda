"""Behavior tests for the SQLite ledger public surface."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from sonda.ledger import Ledger, LedgerViolationError
from sonda.models import Anchor, Claim, Run


def test_add_and_get_claim_roundtrips_every_field(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
    make_anchor: Callable[..., Anchor],
) -> None:
    anchor = make_anchor(path="src/app/main.py", start_line=4, end_line=6)
    claim = make_claim(anchors=[anchor])
    ledger.add_claim(claim)
    assert ledger.get_claim("claim-1") == claim


def test_get_unknown_claim_returns_none(ledger: Ledger) -> None:
    assert ledger.get_claim("nope") is None


def test_list_claims_returns_every_claim_in_a_stable_order(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_claim(make_claim(claim_id="claim-2"))
    ledger.add_claim(make_claim(claim_id="claim-1"))
    assert [claim.id for claim in ledger.list_claims()] == ["claim-1", "claim-2"]


def test_anchors_keep_their_order(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
    make_anchor: Callable[..., Anchor],
) -> None:
    first = make_anchor(path="a.py", start_line=1, end_line=2)
    second = make_anchor(path="b.py", start_line=5, end_line=9)
    ledger.add_claim(make_claim(anchors=[first, second]))
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.anchors == [first, second]


def test_add_run_and_reference_it_from_a_confirmed_claim(
    ledger: Ledger,
    make_run: Callable[..., Run],
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_run(make_run())
    claim = make_claim(tag="confirmed", basis="command:run-1", run_ids=["run-1"])
    ledger.add_claim(claim)
    assert ledger.get_claim("claim-1") == claim


def test_run_ids_keep_their_order(
    ledger: Ledger,
    make_run: Callable[..., Run],
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_run(make_run(run_id="run-1"))
    ledger.add_run(make_run(run_id="run-2"))
    ledger.add_claim(make_claim(basis="command:run-2", run_ids=["run-1", "run-2"]))
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.run_ids == ["run-1", "run-2"]


def test_duplicate_claim_id_is_rejected(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_claim(make_claim())
    with pytest.raises(LedgerViolationError, match="already exists"):
        ledger.add_claim(make_claim())
    assert len(ledger.list_claims()) == 1


def test_duplicate_run_id_is_rejected(ledger: Ledger, make_run: Callable[..., Run]) -> None:
    ledger.add_run(make_run())
    with pytest.raises(LedgerViolationError, match="already exists"):
        ledger.add_run(make_run())


def test_set_freshness_updates_a_stored_claim(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_claim(make_claim())
    ledger.set_freshness("claim-1", "stale")
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.freshness == "stale"


def test_set_freshness_rejects_unknown_values_and_claims(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_claim(make_claim())
    with pytest.raises(LedgerViolationError, match="freshness"):
        ledger.set_freshness("claim-1", "ok")
    with pytest.raises(LedgerViolationError, match="unknown claim"):
        ledger.set_freshness("nope", "fresh")
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.freshness == "fresh"


def test_coverage_limits_are_recorded_outside_the_claims(ledger: Ledger) -> None:
    limit = ledger.add_coverage_limit("scan:entry_points", "search found no entry points")
    assert ledger.list_claims() == []
    assert ledger.list_coverage_limits() == [limit]
    assert ledger.list_coverage_limits()[0].scope == "scan:entry_points"


def test_export_jsonl_writes_claims_and_coverage_limits(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
    tmp_path: Path,
) -> None:
    ledger.add_claim(make_claim(claim_id="claim-a"))
    ledger.add_coverage_limit("scan:routes", "no route rules matched")
    target = tmp_path / "ledger.jsonl"

    ledger.export_jsonl(target)

    records = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]
    assert [record["type"] for record in records] == ["claim", "coverage_limit"]
    assert records[0]["id"] == "claim-a"
    assert records[1]["scope"] == "scan:routes"


def test_claims_survive_reopening_the_ledger(
    tmp_path: Path,
    make_claim: Callable[..., Claim],
) -> None:
    path = tmp_path / "ledger.sqlite3"
    with Ledger(path) as first:
        first.add_claim(make_claim())
    with Ledger(path) as second:
        stored = second.get_claim("claim-1")
    assert stored is not None and stored.statement == make_claim().statement
