"""``GET /api/explain``: a model explanation of one node, always ``inferred``."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_explain_returns_an_inferred_explanation(
    client: TestClient, fixture_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SONDA_LLM_PROVIDER", "fake")
    monkeypatch.setenv("SONDA_LLM_FAKE_REPLIES", '{"text": "This file handles users."}')

    response = client.get("/api/explain", params={"node": "app/api/users.py"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["node"] == "app/api/users.py"
    assert payload["tag"] == "inferred"
    assert payload["text"] == "This file handles users."
    assert payload["basis"].startswith("llm:")


def test_explain_404s_for_a_node_without_confirmed_claims(
    client: TestClient, fixture_repo: Path
) -> None:
    response = client.get("/api/explain", params={"node": "does/not/exist.py"})

    assert response.status_code == 404


def test_explain_refuses_when_no_provider_is_configured(
    client: TestClient, fixture_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SONDA_LLM_PROVIDER", raising=False)

    response = client.get("/api/explain", params={"node": "app/api/users.py"})

    assert response.status_code == 400
