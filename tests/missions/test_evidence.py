"""Model output reaches the ledger only through orchestration, as `inferred` (I-1)."""

from __future__ import annotations

from collections.abc import Callable

from tests.missions.conftest import REPLY_LOCATE, REPLY_NET_GREEN, RunnerBuild, step_of

from sonda.ledger import Ledger


def test_model_output_is_stored_inferred_with_an_llm_basis(
    build_runner: Callable[..., RunnerBuild],
    ledger: Ledger,
) -> None:
    built = build_runner([REPLY_LOCATE, REPLY_NET_GREEN])

    mission = built.runner.start("keep the value pinned", until="net")

    claims = ledger.list_claims()
    assert claims
    for claim in claims:
        assert claim.tag == "inferred"
        assert claim.basis.startswith("llm:")

    recorded_run_ids = {run.id for run in ledger.list_runs()}
    for claim in claims:
        assert set(claim.run_ids) <= recorded_run_ids
    assert set(step_of(mission, "net").run_ids) <= recorded_run_ids
