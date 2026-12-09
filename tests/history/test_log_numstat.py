"""The numstat log parser, verified against real git output."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from scripts import make_fixture
from sonda.gitio import FileStat, GitError, log_numstat

DaysAgo = Callable[[int], date]
NewRepo = Callable[..., Path]
CommitFiles = Callable[..., str]


def test_log_numstat_parses_the_header_and_numstat(
    new_repo: NewRepo, commit_files: CommitFiles, days_ago: DaysAgo
) -> None:
    repo = new_repo()
    day = days_ago(10)
    sha = commit_files(repo, "add sources", day, {"src/main.py": "a = 1\nb = 2\n"})

    commits = log_numstat(repo, 90)

    assert [record.commit for record in commits] == [sha]
    record = commits[0]
    assert record.author == "Fixture Shop"
    assert record.author_email == "fixture@example.invalid"
    assert record.committed_at.tzinfo is not None
    assert record.committed_at.date() == day
    assert record.files == [FileStat(path="src/main.py", added=2, deleted=0, binary=False)]


def test_log_numstat_reports_binary_files(
    new_repo: NewRepo, commit_files: CommitFiles, days_ago: DaysAgo
) -> None:
    repo = new_repo()
    commit_files(repo, "binary asset", days_ago(5), {"assets/logo.bin": b"\x00\x01\x02"})

    (record,) = log_numstat(repo, 90)

    assert record.files == [FileStat(path="assets/logo.bin", added=0, deleted=0, binary=True)]


def test_log_numstat_skips_merge_commits(
    new_repo: NewRepo, commit_files: CommitFiles, days_ago: DaysAgo
) -> None:
    repo = new_repo()
    base = commit_files(repo, "base", days_ago(30), {"src/a.py": "a = 1\n"})
    make_fixture.git(repo, "checkout", "--quiet", "-b", "feature")
    side = commit_files(repo, "side", days_ago(20), {"src/side.py": "s = 1\n"})
    make_fixture.git(repo, "checkout", "--quiet", "main")
    make_fixture.git(repo, "merge", "--quiet", "--no-ff", "--no-commit", "feature")
    (repo / "src/merge_only.py").write_text("m = 1\n", encoding="utf-8", newline="\n")
    merge = commit_files(repo, "merge with an extra file", days_ago(10))

    commits = log_numstat(repo, 400)

    assert sorted(record.commit for record in commits) == sorted([base, side])
    assert merge not in [record.commit for record in commits]


def test_log_numstat_requires_a_repository(tmp_path: Path) -> None:
    with pytest.raises(GitError):
        log_numstat(tmp_path / "nowhere", 90)
