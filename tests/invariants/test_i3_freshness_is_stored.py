"""I-3, ledger side: freshness is stored, never computed here."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from sonda.ledger import Ledger, LedgerViolationError
from sonda.models import Claim


def test_add_claim_stores_the_given_freshness(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    claim = make_claim().model_copy(update={"freshness": "stale"})
    ledger.add_claim(claim)
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.freshness == "stale"


@pytest.mark.parametrize("freshness", ["fresh", "stale", "missing"])
def test_set_freshness_stores_each_allowed_value(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
    freshness: str,
) -> None:
    ledger.add_claim(make_claim())
    ledger.set_freshness("claim-1", freshness)
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.freshness == freshness


def test_set_freshness_rejects_everything_else(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_claim(make_claim())
    with pytest.raises(LedgerViolationError, match="freshness"):
        ledger.set_freshness("claim-1", "recalculated")
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.freshness == "fresh"
