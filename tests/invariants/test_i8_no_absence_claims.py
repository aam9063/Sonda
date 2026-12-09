"""I-8: an empty search is a coverage limit, never evidence of absence."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from sonda.ledger import Ledger, LedgerViolationError, reject_absence_statement
from sonda.models import Claim


def test_empty_search_is_recorded_as_a_coverage_limit_not_a_claim(ledger: Ledger) -> None:
    ledger.add_coverage_limit("scan:entry_points", "search found no entry points")
    assert ledger.list_claims() == []
    limits = ledger.list_coverage_limits()
    assert len(limits) == 1
    assert limits[0].reason == "search found no entry points"


def test_a_note_claim_reporting_absence_is_rejected(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    with pytest.raises(LedgerViolationError, match="absence"):
        ledger.add_claim(make_claim(kind="note", statement="No entry points found in app/"))
    assert ledger.list_claims() == []


def test_a_note_claim_without_absence_is_stored(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_claim(make_claim(kind="note", statement="app/main.py imports FastAPI"))
    assert len(ledger.list_claims()) == 1


def test_reject_absence_statement_helper(ledger: Ledger) -> None:
    with pytest.raises(LedgerViolationError, match="I-8"):
        reject_absence_statement("no matches for route decorators")
    reject_absence_statement("app/api/users.py defines POST /users/")
