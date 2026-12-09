"""``POST /api/verify``: the report, the freshness counts and the ledger write."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts import make_fixture
from sonda.api import create_app
from sonda.cli.scan import run_scan
from sonda.ledger import Ledger


@pytest.fixture
def mutatable_client(tmp_path: Path) -> Iterator[tuple[TestClient, Path]]:
    """A client over its own scanned fixture-shop, safe to mutate per test.

    The session-wide fixture repository is shared, and a claim that turned
    ``stale`` never returns to ``fresh`` on its own (I-3), so mutation tests
    run against a private copy.
    """
    repo = tmp_path / "fixture-shop"
    make_fixture.build(repo)
    run_scan(repo)
    yield TestClient(create_app(repo)), repo


def test_verify_returns_the_report_and_counts_and_leaves_every_claim_fresh(
    client: TestClient,
) -> None:
    response = client.post("/api/verify")

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"report", "freshness_counts"}
    claims = payload["report"]["claims"]
    assert claims
    counts = payload["freshness_counts"]
    assert counts == {"fresh": len(claims), "stale": 0, "missing": 0}
    for claim in claims:
        assert claim["freshness"] == "fresh"
        assert claim["anchors"]


def test_verify_marks_the_mutated_claim_stale_and_stores_the_outcome(
    mutatable_client: tuple[TestClient, Path],
) -> None:
    client, repo = mutatable_client
    target = repo / "app" / "api" / "users.py"
    with Ledger(repo / ".sonda" / "ledger.sqlite3") as ledger:
        anchored = [
            (claim.id, anchor)
            for claim in ledger.list_claims()
            for anchor in claim.anchors
            if anchor.path == "app/api/users.py"
        ]
    assert anchored
    claim_id, anchor = anchored[0]
    lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
    lines[anchor.start_line - 1] = (
        lines[anchor.start_line - 1]
        .replace("router.get", "router.patch", 1)
        .replace("router.post", "router.patch", 1)
    )
    assert ".patch(" in lines[anchor.start_line - 1]
    target.write_text("".join(lines), encoding="utf-8", newline="")

    response = client.post("/api/verify")

    assert response.status_code == 200
    payload = response.json()
    assert payload["freshness_counts"]["stale"] >= 1
    assert payload["freshness_counts"]["missing"] == 0
    stale_ids = {
        check["claim_id"] for check in payload["report"]["claims"] if check["freshness"] == "stale"
    }
    assert stale_ids == {claim_id}
    for check in payload["report"]["claims"]:
        if check["claim_id"] == claim_id:
            assert all(anchor_check["outcome"] == "stale" for anchor_check in check["anchors"])
    with Ledger(repo / ".sonda" / "ledger.sqlite3") as ledger:
        stored = {claim.id: claim.freshness for claim in ledger.list_claims()}
    assert stored[claim_id] == "stale"
    assert all(
        freshness == "fresh" for other_id, freshness in stored.items() if other_id != claim_id
    )


def test_verify_after_a_mutation_clears_it_from_the_served_claims(
    client: TestClient,
) -> None:
    before = client.get("/api/claims", params={"node": "app/api/users.py"}).json()
    assert all(claim["freshness"] == "fresh" for claim in before)

    client.post("/api/verify")

    after = client.get("/api/claims", params={"node": "app/api/users.py"}).json()
    assert all(claim["freshness"] == "fresh" for claim in after)
