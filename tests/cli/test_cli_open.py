"""``sonda open`` through the Typer CLI and its logic function.

No test here serves a real port: ``--json`` exits before serving, and the
serving path is exercised through a stubbed ``serve``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from sonda.cli import app
from sonda.cli import open as open_logic

runner = CliRunner()

OPEN_KEYS = {"repo_root", "url"}


def test_open_json_prints_the_url_and_scans_when_needed(mini_repo: Path) -> None:
    assert not (mini_repo / ".sonda").exists()

    result = runner.invoke(app, ["open", str(mini_repo), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert set(payload) == OPEN_KEYS
    assert payload["repo_root"] == mini_repo.resolve().as_posix()
    assert payload["url"] == "http://127.0.0.1:7777/"
    assert (mini_repo / ".sonda" / "ledger.sqlite3").is_file()
    assert (mini_repo / ".sonda" / "map.json").is_file()


def test_open_json_honours_port_in_the_printed_url(mini_repo: Path) -> None:
    result = runner.invoke(app, ["open", str(mini_repo), "--json", "--port", "9001"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["url"] == "http://127.0.0.1:9001/"


def test_open_rescans_when_the_map_is_missing(mini_repo: Path) -> None:
    first = runner.invoke(app, ["scan", str(mini_repo), "--json"])
    assert first.exit_code == 0, first.output
    (mini_repo / ".sonda" / "map.json").unlink()

    result = runner.invoke(app, ["open", str(mini_repo), "--json"])

    assert result.exit_code == 0, result.output
    assert (mini_repo / ".sonda" / "map.json").is_file()


def test_open_does_not_rescan_when_both_artifacts_exist(mini_repo: Path) -> None:
    first = runner.invoke(app, ["scan", str(mini_repo), "--json"])
    assert first.exit_code == 0, first.output
    map_before = (mini_repo / ".sonda" / "map.json").read_bytes()

    result = runner.invoke(app, ["open", str(mini_repo), "--json"])

    assert result.exit_code == 0, result.output
    assert (mini_repo / ".sonda" / "map.json").read_bytes() == map_before


def test_open_of_a_non_repository_exits_1_with_stderr_only(tmp_path: Path) -> None:
    result = runner.invoke(app, ["open", str(tmp_path), "--json"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "not a git repository" in result.stderr


def test_open_without_json_prints_the_url_and_serves(
    mini_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[Path, int, bool]] = []

    def fake_serve(repo: Path, *, port: int, open_browser: bool) -> int:
        calls.append((repo, port, open_browser))
        return 0

    monkeypatch.setattr(open_logic, "serve", fake_serve)

    result = runner.invoke(app, ["open", str(mini_repo), "--no-browser"])

    assert result.exit_code == 0, result.output
    assert "http://127.0.0.1:7777/" in result.output
    assert calls == [(mini_repo.resolve(), 7777, False)]


def test_open_without_json_passes_the_browser_flag(
    mini_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[Path, int, bool]] = []

    def fake_serve(repo: Path, *, port: int, open_browser: bool) -> int:
        calls.append((repo, port, open_browser))
        return 0

    monkeypatch.setattr(open_logic, "serve", fake_serve)

    result = runner.invoke(app, ["open", str(mini_repo)])

    assert result.exit_code == 0, result.output
    assert calls == [(mini_repo.resolve(), 7777, True)]
