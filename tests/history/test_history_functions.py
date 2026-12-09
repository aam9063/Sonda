"""Churn, co-change and owners as pure functions over parsed commits."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from sonda.gitio import CommitStat, FileStat
from sonda.history import CoChange, churn, cochange, owners

_UTC = UTC

DaysAgo = Callable[[int], date]
NewRepo = Callable[..., Path]
CommitFiles = Callable[..., str]


def _commit(
    commit_id: str,
    committed_at: datetime,
    files: list[FileStat],
    author: str = "",
    author_email: str = "",
) -> CommitStat:
    return CommitStat(
        commit=commit_id,
        author=author,
        author_email=author_email,
        committed_at=committed_at,
        files=files,
    )


def _files(*entries: tuple[str, int, int]) -> list[FileStat]:
    return [
        FileStat(path=path, added=added, deleted=deleted, binary=False)
        for path, added, deleted in entries
    ]


def _author_commit(
    commit_id: str,
    committed_at: datetime,
    author: str,
    author_email: str,
    *paths: str,
) -> CommitStat:
    return _commit(
        commit_id,
        committed_at,
        [FileStat(path=path, added=1, deleted=0, binary=False) for path in paths],
        author=author,
        author_email=author_email,
    )


def test_churn_sums_added_and_deleted_lines_inside_the_window(
    new_repo: NewRepo, commit_files: CommitFiles, days_ago: DaysAgo
) -> None:
    repo = new_repo()
    commit_files(
        repo,
        "initial",
        days_ago(400),
        {"src/main.py": "a\nb\nc\nd\ne\n", "src/keep.py": "k\n"},
    )
    commit_files(repo, "edit", days_ago(10), {"src/main.py": "a\nb\nc\nx\ny\nz\n"})

    assert churn(repo, since_days=90) == {"src/main.py": 5}
    assert churn(repo, since_days=400) == {"src/keep.py": 1, "src/main.py": 10}


def test_churn_excludes_commits_outside_the_window(
    new_repo: NewRepo, commit_files: CommitFiles, days_ago: DaysAgo
) -> None:
    repo = new_repo()
    commit_files(repo, "ancient", days_ago(200), {"src/old.py": "o\n"})
    commit_files(repo, "recent", days_ago(10), {"src/new.py": "n\nx\n"})

    assert churn(repo, since_days=90) == {"src/new.py": 2}


def test_churn_ignores_binary_files(
    new_repo: NewRepo, commit_files: CommitFiles, days_ago: DaysAgo
) -> None:
    repo = new_repo()
    commit_files(
        repo,
        "mixed",
        days_ago(5),
        {"src/data.bin": b"\x00\x01\x02", "src/code.py": "x = 1\n"},
    )

    assert churn(repo, since_days=90) == {"src/code.py": 1}


def test_cochange_counts_pairs_meeting_the_minimum() -> None:
    moment = datetime(2026, 6, 1, 9, 0, tzinfo=_UTC)
    commits = [
        _commit("c1", moment, _files(("a.py", 2, 0), ("b.py", 1, 1))),
        _commit("c2", moment, _files(("a.py", 0, 1), ("b.py", 3, 0))),
        _commit("c3", moment, _files(("a.py", 1, 0), ("c.py", 1, 0))),
    ]

    assert cochange(commits, minimum=2) == [CoChange(a="a.py", b="b.py", count=2)]
    assert cochange(commits, minimum=1) == [
        CoChange(a="a.py", b="b.py", count=2),
        CoChange(a="a.py", b="c.py", count=1),
    ]


def test_cochange_orders_by_count_then_paths() -> None:
    moment = datetime(2026, 6, 1, 9, 0, tzinfo=_UTC)
    commits = [
        _commit("c1", moment, _files(("a.py", 1, 0), ("b.py", 1, 0))),
        _commit("c2", moment, _files(("a.py", 1, 0), ("b.py", 1, 0))),
        _commit("c3", moment, _files(("a.py", 1, 0), ("c.py", 1, 0))),
        _commit("c4", moment, _files(("a.py", 1, 0), ("c.py", 1, 0))),
        _commit("c5", moment, _files(("b.py", 1, 0), ("c.py", 1, 0))),
    ]

    assert cochange(commits, minimum=1) == [
        CoChange(a="a.py", b="b.py", count=2),
        CoChange(a="a.py", b="c.py", count=2),
        CoChange(a="b.py", b="c.py", count=1),
    ]


def test_owners_ranks_most_frequent_first_and_breaks_ties_by_email() -> None:
    base = datetime(2026, 6, 1, 9, 0, tzinfo=_UTC)
    commits = [
        _author_commit("c1", base - timedelta(days=30), "Alice", "alice@dev", "src/x.py"),
        _author_commit("c2", base - timedelta(days=20), "Alice", "alice@dev", "src/x.py"),
        _author_commit("c3", base - timedelta(days=10), "Bob", "bob@dev", "src/x.py"),
        _author_commit("c4", base - timedelta(days=5), "Carol", "carol@dev", "src/y.py"),
        _author_commit("c5", base - timedelta(days=4), "Dave", "dave@dev", "src/y.py"),
    ]

    result = owners(commits, recent_days=90, reference_date=base.date())

    assert result == {"src/x.py": ["Alice", "Bob"], "src/y.py": ["Carol", "Dave"]}


def test_owners_excludes_authors_outside_the_recent_window() -> None:
    base = datetime(2026, 6, 1, 9, 0, tzinfo=_UTC)
    commits = [
        _author_commit("recent", base - timedelta(days=10), "Alice", "alice@dev", "src/x.py"),
        _author_commit("ancient", base - timedelta(days=200), "Bob", "bob@dev", "src/x.py"),
    ]

    assert owners(commits, recent_days=90, reference_date=base.date()) == {"src/x.py": ["Alice"]}
    assert owners(commits, recent_days=300, reference_date=base.date()) == {
        "src/x.py": ["Alice", "Bob"]
    }


def test_owners_defaults_to_the_newest_commit_as_reference() -> None:
    base = datetime(2026, 6, 1, 9, 0, tzinfo=_UTC)
    commits = [
        _author_commit("old", base - timedelta(days=100), "Alice", "alice@dev", "src/x.py"),
        _author_commit("new", base, "Bob", "bob@dev", "src/x.py"),
    ]

    assert owners(commits, recent_days=90) == {"src/x.py": ["Bob"]}


def test_owners_of_an_empty_commit_list_is_empty() -> None:
    assert owners([]) == {}


def test_churn_of_a_repository_without_commits_is_empty(new_repo: NewRepo) -> None:
    repo = new_repo()

    assert churn(repo, since_days=90) == {}


def test_churn_requires_a_repository(tmp_path: Path) -> None:
    with pytest.raises(Exception, match="git"):
        churn(tmp_path / "nowhere", since_days=90)
