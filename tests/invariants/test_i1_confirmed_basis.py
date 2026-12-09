"""I-1: a confirmed claim always carries a rule: or command: basis; llm: is rejected."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from sonda.ledger import Ledger, LedgerViolationError
from sonda.models import Claim, Run


def test_confirmed_with_llm_basis_is_rejected(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    with pytest.raises(LedgerViolationError, match="confirmed"):
        ledger.add_claim(make_claim(tag="confirmed", basis="llm:call-7"))
    assert ledger.list_claims() == []


def test_confirmed_with_rule_basis_is_stored(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_claim(make_claim(tag="confirmed", basis="rule:fastapi-routes"))
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.tag == "confirmed"


def test_confirmed_with_command_basis_is_stored(
    ledger: Ledger,
    make_run: Callable[..., Run],
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_run(make_run())
    ledger.add_claim(make_claim(tag="confirmed", basis="command:run-1", run_ids=["run-1"]))
    assert ledger.get_claim("claim-1") is not None


def test_inferred_with_llm_basis_is_still_allowed(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_claim(make_claim(tag="inferred", basis="llm:call-7"))
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.basis == "llm:call-7"
