"""I-2: every claim carries at least one anchor or one recorded run."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from sonda.ledger import Ledger, LedgerViolationError
from sonda.models import Claim, Run


def test_claim_without_anchor_or_run_is_rejected(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    with pytest.raises(LedgerViolationError, match="I-2"):
        ledger.add_claim(make_claim(anchors=[], run_ids=[]))
    assert ledger.list_claims() == []


def test_an_anchor_alone_satisfies_i2(ledger: Ledger, make_claim: Callable[..., Claim]) -> None:
    ledger.add_claim(make_claim(run_ids=[]))
    assert len(ledger.list_claims()) == 1


def test_a_recorded_run_alone_satisfies_i2(
    ledger: Ledger,
    make_run: Callable[..., Run],
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_run(make_run())
    ledger.add_claim(make_claim(anchors=[], run_ids=["run-1"]))
    assert len(ledger.list_claims()) == 1


def test_an_unknown_run_id_does_not_satisfy_i2(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    with pytest.raises(LedgerViolationError, match="unknown run"):
        ledger.add_claim(make_claim(anchors=[], run_ids=["ghost"]))
    assert ledger.list_claims() == []
