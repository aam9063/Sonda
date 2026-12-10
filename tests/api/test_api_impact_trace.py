"""The impact and trace endpoints over the scanned fixture."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_impact_of_a_repository_lists_its_dependents_and_covering_tests(
    client: TestClient,
) -> None:
    response = client.get("/api/impact", params={"target": "app/repositories/user_repository.py"})

    assert response.status_code == 200
    payload = response.json()
    direct = {node["id"] for node in payload["direct"]}
    assert "app/services/user_service.py" in direct
    assert payload["ring_counts"]["direct"] >= 1


def test_impact_of_an_unknown_target_is_an_empty_report_with_a_reason(
    client: TestClient,
) -> None:
    response = client.get("/api/impact", params={"target": "app/nope.py"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["direct"] == []
    assert payload["reason"] == "unknown node: app/nope.py"


def test_trace_from_a_route_reaches_persistence_and_marks_inferred_hops(
    client: TestClient,
) -> None:
    response = client.get("/api/trace", params={"entry": "GET /users/"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["reaches_persistence"] is True
    confidences = {hop["confidence"] for hop in payload["hops"]}
    assert confidences <= {"confirmed", "inferred"}
    for hop in payload["hops"]:
        if hop["confidence"] == "inferred":
            assert hop["reason"]


def test_trace_of_an_unresolvable_entry_reports_it(client: TestClient) -> None:
    response = client.get("/api/trace", params={"entry": "GET /nope"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["hops"] == []
    assert payload["reason"] == "cannot resolve entry: GET /nope"
