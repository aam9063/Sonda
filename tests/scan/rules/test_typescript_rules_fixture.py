"""The TypeScript rules against the generated fixture-shop repository (S10)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts import make_fixture
from sonda.models import Claim
from sonda.scan import scan_repository
from sonda.scan.rules.typescript_rules import find_typescript_claims

NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def fixture_repo(tmp_path: Path) -> Iterator[Path]:
    repo = tmp_path / "fixture-shop"
    make_fixture.build(repo)
    yield repo


def typescript_claims(fixture_repo: Path) -> list[Claim]:
    scan = scan_repository(fixture_repo)
    return find_typescript_claims(fixture_repo, scan, now=NOW)


def test_fixture_angular_route_users_is_confirmed(fixture_repo: Path) -> None:
    claims = typescript_claims(fixture_repo)

    routes = [claim for claim in claims if claim.basis == "rule:ts:angular-route"]
    assert [(claim.statement, claim.anchors[0].path) for claim in routes] == [
        ('Angular route "users" renders UsersComponent', "web/src/app/app.routes.ts")
    ]
    assert routes[0].kind == "entry_point"


def test_fixture_users_component_is_confirmed(fixture_repo: Path) -> None:
    claims = typescript_claims(fixture_repo)

    components = [
        claim
        for claim in claims
        if claim.statement == 'Angular component UsersComponent with selector "app-users"'
    ]
    assert len(components) == 1
    assert components[0].basis == "rule:ts:angular-component"
    assert components[0].anchors[0].path == "web/src/app/users.component.ts"


def test_fixture_users_service_is_confirmed(fixture_repo: Path) -> None:
    claims = typescript_claims(fixture_repo)

    services = [
        claim for claim in claims if claim.statement == "Angular injectable service UsersService"
    ]
    assert len(services) == 1
    assert services[0].basis == "rule:ts:angular-service"
    assert services[0].anchors[0].path == "web/src/app/users.service.ts"


def test_fixture_generated_and_specless_files_produce_nothing(fixture_repo: Path) -> None:
    claims = typescript_claims(fixture_repo)

    assert all("generated" not in claim.anchors[0].path for claim in claims)
    assert all(claim.kind != "test_location" for claim in claims)
    assert all(claim.tag == "confirmed" and claim.basis.startswith("rule:") for claim in claims)
