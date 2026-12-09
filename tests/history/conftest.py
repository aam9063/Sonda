"""Shared helpers for history tests: throwaway git repositories with dated commits."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, timedelta
from pathlib import Path

import pytest

from scripts import make_fixture


@pytest.fixture
def days_ago() -> Callable[[int], date]:
    """A calendar date a fixed number of days before today, stable within a test."""

    def _days_ago(count: int) -> date:
        return date.today() - timedelta(days=count)

    return _days_ago


@pytest.fixture
def new_repo(tmp_path: Path) -> Callable[[str], Path]:
    """Create an empty git repository under the test's temporary directory."""

    def _new_repo(name: str = "repo") -> Path:
        repo = tmp_path / name
        repo.mkdir()
        make_fixture.git(repo, "init", "--quiet", "--initial-branch=main")
        return repo

    return _new_repo


@pytest.fixture
def commit_files() -> Callable[..., str]:
    """Write files, stage everything and commit with a fixed author date."""

    def _commit_files(
        repo: Path,
        message: str,
        day: date,
        writes: Mapping[str, str | bytes] | None = None,
    ) -> str:
        for relative, content in (writes or {}).items():
            target = repo / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                target.write_bytes(content)
            else:
                target.write_text(content, encoding="utf-8", newline="\n")
        make_fixture.git(repo, "add", "--all")
        make_fixture.git(repo, "commit", "--quiet", "--message", message, date=day.isoformat())
        return make_fixture.git(repo, "rev-parse", "HEAD").strip()

    return _commit_files
