"""Integration: the Python entry points of fixture-shop expected by S10."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts import make_fixture
from sonda.scan import scan_repository
from sonda.scan.rules.python_rules import find_python_claims

NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def fixture_repo(tmp_path: Path) -> Iterator[Path]:
    repo = tmp_path / "fixture-shop"
    make_fixture.build(repo)
    yield repo


def test_fixture_python_entry_points(fixture_repo: Path) -> None:
    scan = scan_repository(fixture_repo)

    claims = find_python_claims(fixture_repo, scan, now=NOW)

    located = {(claim.anchors[0].path, claim.statement) for claim in claims}
    assert ("app/api/users.py", "FastAPI route GET /users/") in located
    assert ("app/api/users.py", "FastAPI route POST /users/") in located
    assert ("app/main.py", "FastAPI route GET /health") in located

    custom = [claim for claim in claims if claim.basis == "rule:py:custom-route-decorator"]
    assert [(claim.anchors[0].path, claim.statement) for claim in custom] == [
        ("app/routes_custom.py", "Custom decorated route GET /legacy/ping")
    ]

    tests = [claim for claim in claims if claim.kind == "test_location"]
    assert [(claim.anchors[0].path, claim.statement) for claim in tests] == [
        ("tests/test_users.py", "pytest test file tests/test_users.py")
    ]


def test_fixture_generated_code_yields_no_claims(fixture_repo: Path) -> None:
    scan = scan_repository(fixture_repo)

    claims = find_python_claims(fixture_repo, scan, now=NOW)

    assert all(not claim.anchors[0].path.startswith("app/generated/") for claim in claims)


def test_fixture_claims_carry_the_trust_contract(fixture_repo: Path) -> None:
    scan = scan_repository(fixture_repo)

    claims = find_python_claims(fixture_repo, scan, now=NOW)

    assert claims, "the fixture must produce Python claims"
    assert all(claim.tag == "confirmed" for claim in claims)
    assert all(claim.basis.startswith("rule:") for claim in claims)
    assert all(claim.freshness == "fresh" for claim in claims)
    assert all(claim.created_at == NOW for claim in claims)
    assert all(claim.anchors[0].commit == scan.head_commit for claim in claims)
    assert all(claim.id.startswith("py-") for claim in claims)
