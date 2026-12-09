"""``sonda verify`` through the Typer CLI and through its logic function."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from sonda.cli import app
from sonda.cli.verify import run_verify
from sonda.verify import VerifyReport

runner = CliRunner()


def test_verify_without_a_ledger_exits_1_with_the_scan_first_message(tmp_path: Path) -> None:
    result = runner.invoke(app, ["verify", str(tmp_path)])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "run sonda scan first" in result.stderr


def test_verify_prints_a_freshness_table_and_summary(mini_repo: Path) -> None:
    assert runner.invoke(app, ["scan", str(mini_repo)]).exit_code == 0

    result = runner.invoke(app, ["verify", str(mini_repo)])

    assert result.exit_code == 0, result.output
    assert "FastAPI route GET /health" in result.output
    assert "fresh" in result.output
    assert "Freshness:" in result.output


def test_verify_json_serializes_the_report_and_ci_adds_should_fail_ci(
    mini_repo: Path,
) -> None:
    assert runner.invoke(app, ["scan", str(mini_repo)]).exit_code == 0

    plain = runner.invoke(app, ["verify", str(mini_repo), "--json"])
    gated = runner.invoke(app, ["verify", str(mini_repo), "--json", "--ci"])

    assert plain.exit_code == 0, plain.output
    payload = json.loads(plain.stdout)
    assert set(payload) == {"claims"}
    assert any(claim["freshness"] == "fresh" for claim in payload["claims"])
    assert gated.exit_code == 0, gated.output
    gated_payload = json.loads(gated.stdout)
    assert set(gated_payload) == {"claims", "should_fail_ci"}
    assert gated_payload["should_fail_ci"] is False


def test_verify_ci_exits_1_after_mutating_an_anchored_file(mini_repo: Path) -> None:
    assert runner.invoke(app, ["scan", str(mini_repo)]).exit_code == 0

    clean = runner.invoke(app, ["verify", str(mini_repo), "--ci"])
    assert clean.exit_code == 0, clean.output

    entry = mini_repo / "app" / "main.py"
    entry.write_text(
        entry.read_text(encoding="utf-8").replace('"status": "ok"', '"status": "degraded"'),
        encoding="utf-8",
        newline="",
    )

    dirty = runner.invoke(app, ["verify", str(mini_repo), "--ci"])
    assert dirty.exit_code == 1


def test_run_verify_returns_the_report_without_the_cli(mini_repo: Path) -> None:
    assert runner.invoke(app, ["scan", str(mini_repo)]).exit_code == 0

    outcome = run_verify(mini_repo, ci=True, base_ref="HEAD")

    assert isinstance(outcome.report, VerifyReport)
    assert outcome.should_fail_ci is False
    assert [check.freshness for check in outcome.report.claims] == ["fresh"]
