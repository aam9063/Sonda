"""S11: basis coherence on write."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from sonda.ledger import Ledger, LedgerViolationError
from sonda.models import Claim, Run


@pytest.mark.parametrize(
    "basis",
    ["", "llmx", "rules:fastapi", "command run-1", "rule:", "command:", "llm:"],
)
def test_basis_must_use_exactly_one_known_prefix_with_a_reference(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
    basis: str,
) -> None:
    with pytest.raises(LedgerViolationError, match="basis"):
        ledger.add_claim(make_claim(basis=basis))
    assert ledger.list_claims() == []


def test_command_basis_requires_a_stored_run(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    with pytest.raises(LedgerViolationError, match="unknown run"):
        ledger.add_claim(make_claim(basis="command:missing-run"))
    assert ledger.list_claims() == []


def test_run_ids_must_reference_stored_runs(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    with pytest.raises(LedgerViolationError, match="unknown run"):
        ledger.add_claim(make_claim(run_ids=["ghost"]))
    assert ledger.list_claims() == []


def test_rule_basis_with_a_non_empty_id_is_accepted(
    ledger: Ledger,
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_claim(make_claim(basis="rule:fastapi-routes"))
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.basis == "rule:fastapi-routes"


def test_command_basis_with_a_stored_run_is_accepted(
    ledger: Ledger,
    make_run: Callable[..., Run],
    make_claim: Callable[..., Claim],
) -> None:
    ledger.add_run(make_run())
    ledger.add_claim(make_claim(basis="command:run-1", run_ids=["run-1"]))
    stored = ledger.get_claim("claim-1")
    assert stored is not None and stored.basis == "command:run-1"
