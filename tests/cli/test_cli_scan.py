"""``sonda scan`` through the Typer CLI and through its logic function."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from sonda.cli import app
from sonda.cli.scan import run_scan
from sonda.ledger import Ledger
from sonda.models import ScanOutput

runner = CliRunner()

DOCUMENTED_KEYS = {
    "repo_root",
    "head_commit",
    "claims_by_tag",
    "coverage_limits",
    "files",
    "nodes",
    "edges",
    "parse_failures",
    "artifacts",
}


def claim_paths(repo: Path) -> list[tuple[str, str]]:
    with Ledger(repo / ".sonda" / "ledger.sqlite3") as ledger:
        return [
            (claim.anchors[0].path, claim.statement)
            for claim in ledger.list_claims()
            if claim.anchors
        ]


def test_scan_writes_both_artifacts_and_the_ledger_holds_the_claims(mini_repo: Path) -> None:
    result = runner.invoke(app, ["scan", str(mini_repo)])

    assert result.exit_code == 0, result.output
    assert (mini_repo / ".sonda" / "ledger.sqlite3").is_file()
    assert (mini_repo / ".sonda" / "map.json").is_file()
    assert ("app/main.py", "FastAPI route GET /health") in claim_paths(mini_repo)
    assert "ledger.sqlite3" in result.output
    assert "map.json" in result.output


def test_scan_json_is_one_object_with_the_documented_keys(mini_repo: Path) -> None:
    result = runner.invoke(app, ["scan", str(mini_repo), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert set(payload) == DOCUMENTED_KEYS
    assert payload["repo_root"] == mini_repo.resolve().as_posix()
    assert payload["claims_by_tag"]["confirmed"] >= 1
    assert payload["claims_by_tag"]["inferred"] == 0
    assert payload["coverage_limits"] > 0
    assert payload["files"] == 5
    assert payload["nodes"] > 0
    assert payload["parse_failures"] == 0
    assert payload["artifacts"] == [".sonda/ledger.sqlite3", ".sonda/map.json"]


def test_second_scan_of_unchanged_content_keeps_claim_ids_and_map_bytes(mini_repo: Path) -> None:
    first = runner.invoke(app, ["scan", str(mini_repo), "--json"])
    assert first.exit_code == 0, first.output
    with Ledger(mini_repo / ".sonda" / "ledger.sqlite3") as ledger:
        ids_first = [claim.id for claim in ledger.list_claims()]
    map_first = (mini_repo / ".sonda" / "map.json").read_bytes()

    second = runner.invoke(app, ["scan", str(mini_repo), "--json"])

    assert second.exit_code == 0, second.output
    with Ledger(mini_repo / ".sonda" / "ledger.sqlite3") as ledger:
        ids_second = [claim.id for claim in ledger.list_claims()]
    assert ids_second == ids_first
    assert (mini_repo / ".sonda" / "map.json").read_bytes() == map_first


def test_scan_of_a_non_repository_exits_1_with_stderr_only(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(tmp_path)])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "not a git repository" in result.stderr


def test_scan_records_a_coverage_limit_for_every_empty_rule_of_the_stack(
    mini_repo: Path,
) -> None:
    result = runner.invoke(app, ["scan", str(mini_repo), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    with Ledger(mini_repo / ".sonda" / "ledger.sqlite3") as ledger:
        limits = ledger.list_coverage_limits()
    scopes = {limit.scope for limit in limits}
    assert scopes == {
        "rule:py:flask-route",
        "rule:py:cli-command",
        "rule:py:custom-route-decorator",
        "rule:py:django-url",
        "rule:py:test-location",
    }
    assert payload["coverage_limits"] == len(limits)


def test_scan_records_no_coverage_limit_for_a_language_with_no_rules(
    plain_repo: Path,
) -> None:
    result = runner.invoke(app, ["scan", str(plain_repo), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["coverage_limits"] == 0
    assert set(payload["claims_by_tag"].values()) == {0}


def test_run_scan_returns_the_payload_without_the_cli(mini_repo: Path) -> None:
    output = run_scan(mini_repo, since_days=90)

    assert isinstance(output, ScanOutput)
    assert output.repo_root == mini_repo.resolve().as_posix()
    assert output.claims_by_tag["confirmed"] >= 1
