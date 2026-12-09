"""``GET /api/claims``: the claims of one node, or of the whole repository."""

from __future__ import annotations

from fastapi.testclient import TestClient

CLAIM_KEYS = {
    "id",
    "kind",
    "statement",
    "tag",
    "basis",
    "anchors",
    "run_ids",
    "freshness",
    "created_at",
    "verified_at",
}


def test_claims_of_a_node_carry_tag_and_anchor(client: TestClient) -> None:
    response = client.get("/api/claims", params={"node": "app/api/users.py"})

    assert response.status_code == 200
    claims = response.json()
    assert len(claims) >= 1
    for claim in claims:
        assert set(claim) == CLAIM_KEYS
        assert claim["tag"] == "confirmed"
        assert claim["basis"].startswith("rule:")
        assert claim["freshness"] == "fresh"
        assert claim["anchors"]
        assert all(anchor["path"] == "app/api/users.py" for anchor in claim["anchors"])
    assert any("users" in claim["statement"].lower() for claim in claims)


def test_claims_of_an_unknown_node_are_an_empty_list(client: TestClient) -> None:
    response = client.get("/api/claims", params={"node": "app/does/not/exist.py"})

    assert response.status_code == 200
    assert response.json() == []


def test_claims_without_node_returns_every_claim(client: TestClient) -> None:
    response = client.get("/api/claims")

    assert response.status_code == 200
    claims = response.json()
    assert len(claims) >= 8
    assert all(set(claim) == CLAIM_KEYS for claim in claims)
    anchored_paths = {anchor["path"] for claim in claims for anchor in claim["anchors"]}
    assert "app/api/users.py" in anchored_paths
