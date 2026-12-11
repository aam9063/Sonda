"""``GET /api/tour``: the five first-day stops, each backed only by confirmed evidence."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient


def test_tour_returns_the_five_stops_in_order(client: TestClient, fixture_repo: Path) -> None:
    response = client.get("/api/tour")

    assert response.status_code == 200
    stops = response.json()
    assert [stop["id"] for stop in stops] == [
        "entry-points",
        "state",
        "tests",
        "maintainer",
        "hottest",
    ]


def test_every_tour_claim_is_confirmed_and_fresh(
    client: TestClient, fixture_repo: Path
) -> None:
    response = client.get("/api/tour")

    stops = response.json()
    for stop in stops:
        for claim in stop["claims"]:
            assert claim["tag"] == "confirmed"
            assert claim["freshness"] == "fresh"


def test_the_hottest_stop_names_a_node(client: TestClient, fixture_repo: Path) -> None:
    response = client.get("/api/tour")

    hottest = response.json()[-1]
    assert hottest["id"] == "hottest"
    assert hottest["node_id"]
    assert hottest["claims"] == []
