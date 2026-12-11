"""The application surface: ``--version``, usage errors and ``--no-llm`` parity."""

from __future__ import annotations

import importlib.metadata
import json
from pathlib import Path

from typer.testing import CliRunner

from sonda.cli import app

runner = CliRunner()


def test_version_prints_the_package_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0, result.output
    assert f"sonda {importlib.metadata.version('sonda-cli')}" in result.stdout


def test_scan_rejects_a_bad_usage_with_exit_code_2(mini_repo: Path) -> None:
    result = runner.invoke(app, ["scan", str(mini_repo), "--since-days", "abc"])

    assert result.exit_code == 2


def test_no_llm_is_accepted_and_changes_nothing(mini_repo: Path) -> None:
    first = runner.invoke(app, ["scan", str(mini_repo), "--json"])
    second = runner.invoke(app, ["scan", str(mini_repo), "--json"])
    without_llm = runner.invoke(app, ["scan", str(mini_repo), "--json", "--no-llm"])
    verify_without_llm = runner.invoke(app, ["verify", str(mini_repo), "--ci", "--no-llm"])

    assert first.exit_code == 0, first.output
    assert second.exit_code == 0, second.output
    assert without_llm.exit_code == 0, without_llm.output
    assert json.loads(first.stdout)["coverage_limits"] > 0
    assert second.stdout == without_llm.stdout
    assert verify_without_llm.exit_code == 0, verify_without_llm.output


def test_help_lists_the_three_commands() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0, result.output
    assert "scan" in result.stdout
    assert "verify" in result.stdout
    assert "open" in result.stdout
