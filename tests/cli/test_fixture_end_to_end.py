"""End to end: ``scan`` then ``verify`` on the generated fixture-shop repository (S10)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from scripts import make_fixture
from sonda.cli import app
from sonda.ledger import Ledger

runner = CliRunner()

S10_CONFIRMED_CLAIMS: set[tuple[str, str]] = {
    ("app/api/users.py", "FastAPI route GET /users/"),
    ("app/api/users.py", "FastAPI route POST /users/"),
    ("app/main.py", "FastAPI route GET /health"),
    ("app/routes_custom.py", "Custom decorated route GET /legacy/ping"),
    ("web/src/app/app.routes.ts", 'Angular route "users" renders UsersComponent'),
    (
        "web/src/app/users.component.ts",
        'Angular component UsersComponent with selector "app-users"',
    ),
    ("web/src/app/users.service.ts", "Angular injectable service UsersService"),
}


@pytest.fixture
def fixture_repo(tmp_path: Path) -> Iterator[Path]:
    repo = tmp_path / "fixture-shop"
    make_fixture.build(repo)
    yield repo


def test_fixture_scan_then_verify_reports_the_entry_points_as_confirmed(
    fixture_repo: Path,
) -> None:
    scan = runner.invoke(app, ["scan", str(fixture_repo), "--json"])
    assert scan.exit_code == 0, scan.output

    payload = json.loads(scan.stdout)
    assert payload["claims_by_tag"]["confirmed"] >= len(S10_CONFIRMED_CLAIMS)
    assert payload["parse_failures"] == 0
    assert (fixture_repo / ".sonda" / "map.json").is_file()

    with Ledger(fixture_repo / ".sonda" / "ledger.sqlite3") as ledger:
        located = {
            (claim.anchors[0].path, claim.statement)
            for claim in ledger.list_claims()
            if claim.tag == "confirmed" and claim.anchors
        }
    assert S10_CONFIRMED_CLAIMS <= located

    verify = runner.invoke(app, ["verify", str(fixture_repo), "--json", "--ci"])
    assert verify.exit_code == 0, verify.output
    verify_payload = json.loads(verify.stdout)
    assert verify_payload["should_fail_ci"] is False
    assert all(claim["freshness"] == "fresh" for claim in verify_payload["claims"])
