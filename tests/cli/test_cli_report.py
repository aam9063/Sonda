"""``sonda report`` logic through ``run_report``, without the CLI registration."""

from __future__ import annotations

from pathlib import Path

import pytest

from sonda.cli.errors import CliError
from sonda.cli.report import ReportOutput, run_report
from sonda.cli.scan import run_scan
from sonda.cli.verify import run_verify


def test_run_report_writes_markdown_and_html_and_returns_the_payload(
    mini_repo: Path,
) -> None:
    run_scan(mini_repo)

    outcome = run_report(mini_repo)

    assert isinstance(outcome, ReportOutput)
    assert outcome.claims_fresh > 0
    assert outcome.claims_total == outcome.claims_fresh
    assert outcome.excluded == 0
    assert outcome.head_commit
    assert outcome.markdown_path == ".sonda/report.md"
    assert outcome.html_path == ".sonda/report.html"
    markdown = (mini_repo / ".sonda" / "report.md").read_text(encoding="utf-8")
    page = (mini_repo / ".sonda" / "report.html").read_text(encoding="utf-8")
    assert "FastAPI route GET /health" in markdown
    assert "FastAPI route GET /health" in page
    assert page.startswith("<!DOCTYPE html>")


def test_run_report_keeps_only_fresh_claims_after_a_mutation(mini_repo: Path) -> None:
    run_scan(mini_repo)
    run_report(mini_repo)
    entry = mini_repo / "app" / "main.py"
    entry.write_text(
        entry.read_text(encoding="utf-8").replace('"status": "ok"', '"status": "degraded"'),
        encoding="utf-8",
        newline="",
    )
    run_verify(mini_repo)

    outcome = run_report(mini_repo)

    assert outcome.claims_fresh < outcome.claims_total
    assert outcome.excluded == outcome.claims_total - outcome.claims_fresh
    markdown = (mini_repo / ".sonda" / "report.md").read_text(encoding="utf-8")
    assert '"status": "ok"' not in markdown


def test_run_report_without_a_ledger_raises_the_scan_first_error(tmp_path: Path) -> None:
    with pytest.raises(CliError, match="run sonda scan first"):
        run_report(tmp_path)
